"""Nguồn dữ liệu bổ sung (ngoài 3 bộ thu thập FPT Shop / TGDĐ / Tiki):

1. Website bất kỳ mô tả bằng CSS selector trong config/sources.json  -> WebConfigCollector
   (requests + BeautifulSoup, kiểm tra robots.txt, nghỉ giữa các trang, đọc được cả file HTML trên máy)
2. Dataset CSV lịch sử giá (nhiều nguồn, nhiều thời điểm)              -> import_price_csv
3. Xuất toàn bộ lịch sử giá ra CSV cùng định dạng để nhập lại             -> export_history_csv

Định dạng CSV dùng chung (cột bắt buộc: product, source, price, collected_at):
    product, source, price, collected_at, original_price, url, brand, cpu, ram_gb, storage_gb,
    screen_inch, external_id, origin
"""
from __future__ import annotations

import json
import logging
import re
import time
from pathlib import Path
from urllib import robotparser
from urllib.parse import urljoin, urlparse

import pandas as pd
import requests
from bs4 import BeautifulSoup

from . import config, db
from .processing import clean_items, strip_accents

log = logging.getLogger(__name__)

_DIGITS = re.compile(r"\d+")


def parse_price(text) -> int | None:
    """Chuỗi giá kiểu Việt Nam -> số nguyên đồng.

    >>> parse_price("15.990.000₫"), parse_price("15,990,000 đ"), parse_price("Liên hệ")
    (15990000, 15990000, None)
    """
    if text is None or (isinstance(text, float) and pd.isna(text)):
        return None
    if isinstance(text, (int, float)):
        return int(text) if text > 0 else None
    digits = "".join(_DIGITS.findall(str(text)))
    return int(digits) if digits and int(digits) > 0 else None


def slugify(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", strip_accents(name).lower()).strip("_") or "nguon"


def ensure_source(conn, name: str, base_url: str | None = None) -> str:
    """Tìm nguồn theo code hoặc tên; chưa có thì tạo mới. Trả về code."""
    row = conn.execute("SELECT code FROM sources WHERE code = ? OR lower(name) = lower(?)",
                       (name, name)).fetchone()
    if row:
        return row["code"]
    code = slugify(name)
    conn.execute("INSERT OR IGNORE INTO sources (code, name, base_url) VALUES (?, ?, ?)", (code, name, base_url))
    return code


# =================================================================== website theo cấu hình
def _is_url(s: str) -> bool:
    return s.startswith(("http://", "https://"))


class WebConfigCollector:
    """Thu thập 1 website mô tả bằng CSS selector, VD:

    {"name": "DemoShop", "base_url": "https://demo.example", "pages": ["data/sample/demo_shop.html"],
     "delay": 3, "selectors": {"item": ".product-item", "name": ".product-name",
                               "price": ".price-current", "old_price": ".price-old",
                               "link": "a", "image": "img", "out_of_stock": ".sold-out"}}
    """

    def __init__(self, name: str, pages: list[str], selectors: dict, base_url: str | None = None,
                 delay: float = config.REQUEST_DELAY, respect_robots: bool = True,
                 session: requests.Session | None = None):
        self.name, self.pages, self.sel, self.base_url = name, pages, selectors, base_url
        self.delay, self.respect_robots = delay, respect_robots
        self.session = session or requests.Session()
        self.session.headers.setdefault("User-Agent", config.USER_AGENT)
        self.code = slugify(name)

    @classmethod
    def from_config(cls, cfg: dict) -> "WebConfigCollector":
        pages = [p if _is_url(p) else str((config.BASE_DIR / p).resolve()) for p in cfg["pages"]]
        return cls(cfg["name"], pages, cfg["selectors"], cfg.get("base_url"),
                   cfg.get("delay", config.REQUEST_DELAY))

    def allowed(self, url: str) -> bool:
        """Tôn trọng robots.txt của website (không đọc được robots.txt thì cho phép)."""
        if not self.respect_robots:
            return True
        parts = urlparse(url)
        try:
            resp = self.session.get(f"{parts.scheme}://{parts.netloc}/robots.txt", timeout=config.REQUEST_TIMEOUT)
            if resp.status_code >= 400:
                return True
            rp = robotparser.RobotFileParser()
            rp.parse(resp.text.splitlines())
            return rp.can_fetch(config.USER_AGENT, url)
        except requests.RequestException:
            return True

    def fetch(self, page: str) -> str:
        if not _is_url(page):
            return Path(page).read_text(encoding="utf-8")
        if not self.allowed(page):
            raise PermissionError(f"robots.txt không cho phép thu thập: {page}")
        resp = self.session.get(page, timeout=config.REQUEST_TIMEOUT)
        resp.raise_for_status()
        resp.encoding = resp.apparent_encoding or resp.encoding
        return resp.text

    def parse(self, html: str, page: str) -> list[dict]:
        soup = BeautifulSoup(html, "lxml")
        items = []
        for card in soup.select(self.sel["item"]):
            name_el, price_el = card.select_one(self.sel["name"]), card.select_one(self.sel["price"])
            if not name_el or not price_el:
                continue
            if self.sel.get("out_of_stock") and card.select_one(self.sel["out_of_stock"]):
                continue  # hết hàng: không ghi giá
            name = " ".join(name_el.get_text(" ").split())
            price = parse_price(price_el.get_text())
            if not name or price is None:
                continue
            old_el = card.select_one(self.sel["old_price"]) if self.sel.get("old_price") else None
            link = card.select_one(self.sel["link"]) if self.sel.get("link") else None
            img = card.select_one(self.sel["image"]) if self.sel.get("image") else None
            url = urljoin(self.base_url or page, link["href"]) if link is not None and link.get("href") else None
            items.append({
                "source": self.code, "external_id": url or name, "name": name, "brand": None,
                "price": price, "original_price": parse_price(old_el.get_text()) if old_el else price,
                "url": url, "image_url": img.get("src") if img is not None else None,
                "keyword": self.name, "specs_text": card.get_text(" "),
            })
        return items

    def collect(self) -> list[dict]:
        out: list[dict] = []
        for i, page in enumerate(self.pages):
            if i and _is_url(page):
                time.sleep(self.delay)
            out.extend(self.parse(self.fetch(page), page))   # lỗi trang -> để pipeline ghi log
        return out


def load_web_sources(path: Path | None = None, only_enabled: bool = True) -> list[dict]:
    path = Path(path or config.WEB_SOURCES_FILE)
    if not path.exists():
        return []
    sites = json.loads(path.read_text(encoding="utf-8")).get("websites", [])
    return [s for s in sites if s.get("enabled", True) or not only_enabled]


def run_web_collection(path: Path | None = None) -> dict:
    """Thu thập mọi website đang bật trong config/sources.json, ghi log như các nguồn khác."""
    from .pipeline import save_items

    db.init_db()
    summary = {"found": 0, "saved": 0, "errors": []}
    collected_at = db.now_str()
    for cfg in load_web_sources(path):
        started = db.now_str()
        collector = WebConfigCollector.from_config(cfg)
        try:
            collector.code = ensure_source_code(cfg["name"], cfg.get("base_url"))
            raw = collector.collect()
            for r in raw:
                r["source"] = collector.code
            clean = clean_items(raw)
            saved = save_items(clean, collected_at)
            summary["found"] += len(clean)
            summary["saved"] += saved
            db.log_crawl(started, collector.code, "(cấu hình)", len(clean), saved, "ok",
                         f"{len(raw)} sản phẩm đọc được, {len(clean)} laptop hợp lệ")
        except Exception as exc:
            summary["errors"].append(f"{cfg['name']}: {exc}")
            db.log_crawl(started, collector.code, "(cấu hình)", 0, 0, "error", str(exc)[:500])
    return summary


def ensure_source_code(name: str, base_url: str | None = None) -> str:
    with db.get_conn() as conn:
        return ensure_source(conn, name, base_url)


# =================================================================== dataset CSV
REQUIRED = {"product", "source", "price", "collected_at"}
OPTIONAL_TEXT = ("url", "image_url", "brand", "cpu", "model_code")
OPTIONAL_NUM = ("ram_gb", "storage_gb", "screen_inch")


def read_price_csv(path) -> pd.DataFrame:
    """Đọc & làm sạch file CSV lịch sử giá. Chấp nhận 'name' thay cho 'product'."""
    df = pd.read_csv(path)
    df.columns = [c.strip().lower() for c in df.columns]
    if "product" not in df.columns and "name" in df.columns:
        df = df.rename(columns={"name": "product"})
    if "source" not in df.columns and "source_name" in df.columns:
        df = df.rename(columns={"source_name": "source"})
    missing = REQUIRED - set(df.columns)
    if missing:
        raise ValueError(f"File CSV thiếu cột: {', '.join(sorted(missing))}")
    df["price"] = df["price"].map(parse_price)
    if "original_price" in df.columns:
        df["original_price"] = df["original_price"].map(parse_price)
    else:
        df["original_price"] = None
    if "in_stock" in df.columns:   # dataset có cột còn hàng: bỏ các dòng hết hàng
        df = df[~df["in_stock"].astype(str).str.lower().isin({"0", "false", "no", "hết hàng"})]
    df["collected_at"] = pd.to_datetime(df["collected_at"], errors="coerce")
    df["product"] = df["product"].astype(str).str.strip()
    df["source"] = df["source"].astype(str).str.strip()
    return df.dropna(subset=["product", "source", "price", "collected_at"]).sort_values("collected_at")


def import_price_csv(path, origin: str = "dataset") -> dict:
    """Nhập dataset lịch sử giá. Nhập lại cùng file không tạo bản ghi trùng.

    origin: 'dataset' (dữ liệu thật từ file), 'crawl' (bản xuất của chính hệ thống) hoặc 'simulated'.
    """
    df = read_price_csv(path)
    if "origin" not in df.columns:
        df["origin"] = origin
    if "external_id" not in df.columns:
        df["external_id"] = None
    ext = df["external_id"].astype("object")
    if "url" in df.columns:
        ext = ext.fillna(df["url"])
    df["external_id"] = ext.fillna(df["product"]).astype(str)

    db.init_db()
    result = {"rows": len(df), "products": 0, "inserted": 0}
    with db.get_conn() as conn:
        codes = {s: ensure_source(conn, s) for s in df["source"].unique()}
        df["source_code"] = df["source"].map(codes)

        # 1 sản phẩm = 1 cặp (nguồn, mã): lấy dòng mới nhất để suy ra thông số qua bước làm sạch chung
        last = df.groupby(["source_code", "external_id"]).tail(1)
        raw = [{"source": r.source_code, "external_id": r.external_id, "name": r.product, "brand": None,
                "price": r.price, "original_price": r.original_price, "url": getattr(r, "url", None),
                "image_url": None, "keyword": "dataset", "specs_text": ""} for r in last.itertuples()]
        clean = clean_items(raw).set_index(["source", "external_id"])
        pids = {}
        for r in last.itertuples():
            key = (r.source_code, r.external_id)
            data = clean.loc[key].to_dict() if key in clean.index else {"name": r.product}
            for col in OPTIONAL_TEXT + OPTIONAL_NUM:   # cột có sẵn trong CSV ưu tiên hơn giá trị suy ra
                val = getattr(r, col, None)
                if val is not None and not (isinstance(val, float) and pd.isna(val)):
                    data[col] = val
            data = {k: (None if isinstance(v, float) and pd.isna(v) else v)
                    for k, v in data.items() if k in db.PRODUCT_FIELDS}
            data.setdefault("keyword", "dataset")
            pids[key] = db.upsert_product(conn, r.source_code, r.external_id, data,
                                          r.collected_at.strftime("%Y-%m-%d %H:%M:%S"))
        result["products"] = len(pids)

        existing = set(conn.execute("SELECT product_id, collected_at FROM price_history").fetchall())
        existing = {(a, b) for a, b in existing}
        for r in df.itertuples():
            pid = pids[(r.source_code, r.external_id)]
            ts = r.collected_at.strftime("%Y-%m-%d %H:%M:%S")
            if (pid, ts) in existing:
                continue
            orig = r.original_price if r.original_price and not pd.isna(r.original_price) else None
            db.insert_price(conn, pid, int(r.price), int(orig) if orig else None, ts,
                            origin=r.origin, skip_if_same=False)
            existing.add((pid, ts))
            result["inserted"] += 1
    return result


def export_history_csv(path, include_simulated: bool = False) -> int:
    """Xuất lịch sử giá ra CSV theo định dạng dùng chung (nhập lại được bằng import_price_csv)."""
    sql = (
        "SELECT p.name AS product, s.name AS source, h.price, h.original_price, h.collected_at, "
        "p.url, p.image_url, p.brand, p.cpu, p.ram_gb, p.storage_gb, p.screen_inch, p.model_code, "
        "p.external_id, h.origin "
        "FROM price_history h JOIN products p ON p.id = h.product_id JOIN sources s ON s.id = p.source_id"
    )
    if not include_simulated:
        sql += " WHERE h.origin != 'simulated'"
    df = db.query_df(sql + " ORDER BY h.collected_at, p.id")
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(path, index=False, encoding="utf-8-sig")
    return len(df)
