"""Thu thập dữ liệu giá laptop từ các nguồn trực tuyến.

- FPT Shop:  POST https://papi.fptshop.com.vn/gw/v1/public/fulltext-search-service/search  (API JSON)
- TGDĐ:      Web scraping HTML https://www.thegioididong.com/tim-kiem?key=...            (BeautifulSoup)
- Tiki:      GET  https://tiki.vn/api/v2/products?q=...                                  (API JSON)

Mỗi collector trả về danh sách dict "thô" có cùng cấu trúc để bước xử lý dùng chung.
"""
from __future__ import annotations

import re
import time

import requests
from bs4 import BeautifulSoup
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from . import config


def make_session() -> requests.Session:
    """Session có retry tự động khi lỗi mạng / HTTP 429, 5xx."""
    session = requests.Session()
    retry = Retry(total=2, read=1, backoff_factor=1.0, status_forcelist=(429, 500, 502, 503, 504),
                  allowed_methods=("GET", "POST"))
    session.mount("https://", HTTPAdapter(max_retries=retry))
    session.headers.update({"User-Agent": config.USER_AGENT, "Accept": "application/json"})
    return session


class TikiCollector:
    code = "tiki"
    URL = "https://tiki.vn/api/v2/products"
    PAGE_SIZE = 40

    def __init__(self, session: requests.Session | None = None):
        self.session = session or make_session()

    def search(self, keyword: str, max_items: int = 40) -> list[dict]:
        items: list[dict] = []
        page = 1
        while len(items) < max_items:
            resp = self.session.get(
                self.URL,
                params={"q": keyword, "limit": self.PAGE_SIZE, "page": page},
                timeout=config.REQUEST_TIMEOUT,
            )
            resp.raise_for_status()
            payload = resp.json()
            data = payload.get("data") or []
            for it in data:
                items.append({
                    "source": self.code,
                    "external_id": str(it.get("id")),
                    "name": it.get("name"),
                    "brand": it.get("brand_name"),
                    "price": it.get("price"),
                    "original_price": it.get("original_price") or it.get("list_price"),
                    "url": f"https://tiki.vn/{it.get('url_path') or it.get('url_key', '')}",
                    "image_url": it.get("thumbnail_url"),
                    "keyword": keyword,
                })
            last_page = (payload.get("paging") or {}).get("last_page", page)
            if not data or page >= last_page:
                break
            page += 1
            time.sleep(config.REQUEST_DELAY)
        return items[:max_items]


class FptShopCollector:
    code = "fptshop"
    URL = "https://papi.fptshop.com.vn/gw/v1/public/fulltext-search-service/search"
    PAGE_SIZE = 40           # API giới hạn tối đa 50
    LAPTOP_SLUG = "may-tinh-xach-tay/"

    def __init__(self, session: requests.Session | None = None):
        self.session = session or make_session()

    def search(self, keyword: str, max_items: int = 40) -> list[dict]:
        items: list[dict] = []
        skip = 0
        while len(items) < max_items:
            body = {
                "keyword": keyword,
                "sortMethod": "noi-bat",
                "pipeline": "Normal",
                "skipCount": skip,
                "maxResultCount": self.PAGE_SIZE,
            }
            resp = self.session.post(self.URL, json=body, timeout=config.REQUEST_TIMEOUT)
            resp.raise_for_status()
            payload = resp.json()
            data = payload.get("items") or []
            for it in data:
                slug = it.get("slug") or ""
                if not slug.startswith(self.LAPTOP_SLUG):   # chỉ lấy ngành hàng laptop
                    continue
                brand = it.get("brand")
                image = it.get("image")
                items.append({
                    "source": self.code,
                    "external_id": str(it.get("code")),
                    "name": it.get("displayName") or it.get("name"),
                    "brand": brand.get("name") if isinstance(brand, dict) else brand,
                    "price": it.get("currentPrice") or it.get("price"),
                    "original_price": it.get("originalPrice"),
                    "url": f"https://fptshop.com.vn/{slug}",
                    "image_url": image.get("src") if isinstance(image, dict) else image,
                    "keyword": keyword,
                })
            skip += self.PAGE_SIZE
            if not data or skip >= min(payload.get("totalCount", 0), 1000):
                break
            time.sleep(config.REQUEST_DELAY)
        return items[:max_items]


class TgddCollector:
    """Web scraping trang danh sách laptop của Thế Giới Di Động bằng BeautifulSoup.

    Trang tìm kiếm tự chuyển hướng về trang danh mục (VD: /laptop-asus); phân trang bằng ?p=N
    (mỗi trang trả về danh sách tích lũy, nên ta loại trùng theo data-product-code).
    """
    code = "tgdd"
    BASE = "https://www.thegioididong.com"
    MAX_PAGES = 3
    DELAY = 3.0   # TGDĐ chặn IP nếu gửi request dồn dập -> nghỉ lâu hơn giữa các trang

    def __init__(self, session: requests.Session | None = None):
        self.session = session or make_session()
        self.session.headers.update({"Accept": "text/html,application/xhtml+xml"})

    @staticmethod
    def _money(text: str) -> int | None:
        digits = re.sub(r"[^\d]", "", text)
        return int(digits) if digits else None

    def parse_cards(self, html: str, keyword: str) -> list[dict]:
        soup = BeautifulSoup(html, "lxml")
        items = []
        for card in soup.select("div[data-product-code]"):
            link = card.select_one("a[title]")
            if not link or not link.get("href", "").startswith(("/laptop", "/macbook")):
                continue
            # Các chuỗi dạng "15.040.000đ": cái đầu là giá bán, cái thứ hai (nếu có) là giá gốc
            prices = [self._money(t) for t in card.stripped_strings if re.fullmatch(r"[\d.]+\s*[đ₫]", t)]
            if not prices:
                continue
            chips = [d.get_text(strip=True) for d in card.select("a.flex-wrap div")]
            img = card.select_one("img[alt]")
            items.append({
                "source": self.code,
                "external_id": card["data-product-code"],
                "name": link["title"],
                "brand": None,
                "price": prices[0],
                "original_price": prices[1] if len(prices) > 1 else prices[0],
                "url": self.BASE + link["href"],
                "image_url": img.get("src") if img else None,
                "keyword": keyword,
                "specs_text": " ".join(chips),   # VD: "14 inch RAM 16 GB SSD 512 GB"
            })
        return items

    def search(self, keyword: str, max_items: int = 40) -> list[dict]:
        resp = self.session.get(f"{self.BASE}/tim-kiem", params={"key": keyword},
                                timeout=config.REQUEST_TIMEOUT)
        resp.raise_for_status()
        list_url = resp.url.split("?")[0] if "tim-kiem" not in resp.url else None
        seen: dict[str, dict] = {}
        html = resp.text
        for page in range(1, self.MAX_PAGES + 1):
            new = [it for it in self.parse_cards(html, keyword) if it["external_id"] not in seen]
            for it in new:
                seen[it["external_id"]] = it
            if not new or len(seen) >= max_items or list_url is None:
                break
            time.sleep(self.DELAY)
            r = self.session.get(list_url, params={"p": page + 1}, timeout=config.REQUEST_TIMEOUT)
            r.raise_for_status()
            html = r.text
        return list(seen.values())[:max_items]


COLLECTORS = {c.code: c for c in (FptShopCollector, TgddCollector, TikiCollector)}
