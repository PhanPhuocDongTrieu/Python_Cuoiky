"""Điều phối thu thập: chạy các collector và lưu kết quả vào CSDL."""
from __future__ import annotations

import json
import logging
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from . import config
from .collectors import BaseCollector, CsvCollector, PriceRecord, SampleCollector, WebCollector
from .database import Database

log = logging.getLogger(__name__)


@dataclass
class SaveResult:
    source: str
    received: int
    inserted: int

    def __str__(self) -> str:
        return f"{self.source}: nhận {self.received} bản ghi, lưu mới {self.inserted}"


def save_records(db: Database, records: list[PriceRecord], kind: str = "website",
                 base_url: str | None = None) -> int:
    """Lưu danh sách PriceRecord vào CSDL. Trả về số bản ghi giá mới."""
    inserted = 0
    product_ids: dict[str, int] = {}
    source_ids: dict[str, int] = {}
    listing_ids: dict[tuple[int, int], int] = {}
    with db.transaction():
        for r in records:
            if r.product not in product_ids:
                product_ids[r.product] = db.upsert_product(
                    r.product, brand=r.brand, cpu=r.cpu, ram_gb=r.ram_gb,
                    storage_gb=r.storage_gb, screen_inch=r.screen_inch)
            if r.source not in source_ids:
                source_ids[r.source] = db.upsert_source(r.source, kind=kind, base_url=base_url)
            key = (product_ids[r.product], source_ids[r.source])
            if key not in listing_ids:
                listing_ids[key] = db.upsert_listing(*key, url=r.url)
            if db.add_price(listing_ids[key], r.price, r.in_stock, r.collected_at):
                inserted += 1
    return inserted


def run_collector(db: Database, collector: BaseCollector) -> SaveResult:
    records = collector.collect()
    inserted = save_records(db, records, kind=collector.kind, base_url=collector.base_url)
    result = SaveResult(collector.name, len(records), inserted)
    log.info(str(result))
    return result


def load_web_sources(path: str | Path | None = None, only_enabled: bool = True) -> list[WebCollector]:
    """Đọc config/sources.json và tạo WebCollector cho các nguồn đang bật."""
    path = Path(path) if path else config.SOURCES_FILE
    if not path.exists():
        return []
    items = json.loads(path.read_text(encoding="utf-8")).get("websites", [])
    return [WebCollector.from_config(c) for c in items if c.get("enabled", True) or not only_enabled]


def collect_websites(db: Database, sources_file: str | Path | None = None) -> list[SaveResult]:
    return [run_collector(db, c) for c in load_web_sources(sources_file)]


def import_csv(db: Database, path: str | Path) -> SaveResult:
    return run_collector(db, CsvCollector(path))


def seed_sample(db: Database, days: int = 120, seed: int = 42) -> SaveResult:
    return run_collector(db, SampleCollector(days=days, seed=seed))


def run_periodically(db: Database, interval_minutes: float = config.DEFAULT_INTERVAL_MINUTES,
                     times: int | None = None, sources_file: str | Path | None = None,
                     on_result=print, sleep=time.sleep) -> int:
    """Thu thập website lặp lại mỗi `interval_minutes` phút (Ctrl+C để dừng).

    `times`: số lần chạy (None = chạy mãi). Trả về số lần đã chạy.
    """
    done = 0
    try:
        while times is None or done < times:
            started = datetime.now()
            on_result(f"[{started:%d/%m/%Y %H:%M:%S}] Lần thu thập #{done + 1}")
            try:
                for r in collect_websites(db, sources_file):
                    on_result(f"  {r}")
            except Exception as exc:  # lỗi 1 lần không làm dừng vòng lặp
                log.exception("Thu thập lỗi: %s", exc)
                on_result(f"  Lỗi: {exc}")
            done += 1
            if times is None or done < times:
                sleep(interval_minutes * 60)
    except KeyboardInterrupt:
        on_result("Đã dừng thu thập định kỳ.")
    return done
