"""Thu thập giá từ website bằng requests + BeautifulSoup.

Mỗi website được mô tả trong config/sources.json bằng các CSS selector, vì vậy
thêm website mới chỉ cần sửa file cấu hình, không cần sửa code:

{
  "name": "Ten cua hang",
  "base_url": "https://example.com",
  "pages": ["https://example.com/laptop?page=1"],
  "selectors": {
    "item":  ".product-item",      # khung chứa 1 sản phẩm
    "name":  ".product-name",      # tên sản phẩm (trong item)
    "price": ".price",             # giá (trong item)
    "link":  "a",                  # (tuỳ chọn) đường dẫn chi tiết
    "out_of_stock": ".sold-out"    # (tuỳ chọn) có phần tử này -> hết hàng
  }
}

Trang có thể là URL http(s) hoặc đường dẫn file HTML trên máy (để thử nghiệm).
"""
from __future__ import annotations

import logging
import time
from datetime import datetime
from pathlib import Path
from urllib import robotparser
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup

from .. import config
from .base import BaseCollector, PriceRecord, guess_brand, parse_price, parse_specs

log = logging.getLogger(__name__)


class WebCollector(BaseCollector):
    kind = "website"
    enabled = True

    def __init__(self, name: str, pages: list[str], selectors: dict[str, str],
                 base_url: str | None = None, delay: float = config.REQUEST_DELAY,
                 respect_robots: bool = True):
        super().__init__(name, base_url)
        self.pages = pages
        self.sel = selectors
        self.delay = delay
        self.respect_robots = respect_robots
        self.session = requests.Session()
        self.session.headers["User-Agent"] = config.USER_AGENT

    @classmethod
    def from_config(cls, cfg: dict) -> "WebCollector":
        pages = [str((config.BASE_DIR / p).resolve()) if not _is_url(p) else p for p in cfg["pages"]]
        obj = cls(name=cfg["name"], pages=pages, selectors=cfg["selectors"],
                  base_url=cfg.get("base_url"), delay=cfg.get("delay", config.REQUEST_DELAY))
        obj.enabled = bool(cfg.get("enabled", True))
        return obj

    # ------------------------------------------------------------------ fetch
    def _allowed(self, url: str) -> bool:
        if not self.respect_robots:
            return True
        parts = urlparse(url)
        rp = robotparser.RobotFileParser()
        try:
            resp = self.session.get(f"{parts.scheme}://{parts.netloc}/robots.txt", timeout=config.REQUEST_TIMEOUT)
            if resp.status_code >= 400:
                return True  # không có robots.txt
            rp.parse(resp.text.splitlines())
            return rp.can_fetch(config.USER_AGENT, url)
        except requests.RequestException:
            return True

    def fetch(self, page: str) -> str:
        if not _is_url(page):
            return Path(page).read_text(encoding="utf-8")
        if not self._allowed(page):
            raise PermissionError(f"robots.txt không cho phép thu thập: {page}")
        resp = self.session.get(page, timeout=config.REQUEST_TIMEOUT)
        resp.raise_for_status()
        resp.encoding = resp.apparent_encoding or resp.encoding
        return resp.text

    # ------------------------------------------------------------------ parse
    def parse(self, html: str, page: str, now: datetime) -> list[PriceRecord]:
        soup = BeautifulSoup(html, "lxml")
        records = []
        for item in soup.select(self.sel["item"]):
            name_el = item.select_one(self.sel["name"])
            price_el = item.select_one(self.sel["price"])
            if not name_el or not price_el:
                continue
            name = " ".join(name_el.get_text(" ").split())
            price = parse_price(price_el.get_text())
            if not name or price is None:
                continue
            url = None
            if self.sel.get("link"):
                a = item.select_one(self.sel["link"])
                if a and a.get("href"):
                    url = urljoin(self.base_url or page, a["href"])
            in_stock = not (self.sel.get("out_of_stock") and item.select_one(self.sel["out_of_stock"]))
            specs = parse_specs(name + " " + item.get_text(" "))
            records.append(PriceRecord(product=name, source=self.name, price=price,
                                       collected_at=now, url=url, in_stock=in_stock,
                                       brand=guess_brand(name), **specs))
        return records

    def collect(self) -> list[PriceRecord]:
        now = datetime.now().replace(microsecond=0)
        out: list[PriceRecord] = []
        for i, page in enumerate(self.pages):
            if i and _is_url(page):
                time.sleep(self.delay)
            try:
                out.extend(self.parse(self.fetch(page), page, now))
            except Exception as exc:  # 1 trang lỗi không làm dừng cả nguồn
                log.warning("[%s] lỗi khi đọc %s: %s", self.name, page, exc)
        log.info("[%s] thu được %d sản phẩm", self.name, len(out))
        return out


def _is_url(s: str) -> bool:
    return s.startswith(("http://", "https://"))
