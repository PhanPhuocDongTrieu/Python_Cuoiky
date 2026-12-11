"""Sinh bộ dữ liệu mẫu (giả lập) giá laptop theo thời gian tại nhiều cửa hàng.

Dữ liệu được sinh ngẫu nhiên có kiểm soát (seed cố định) để demo khi chưa
thu thập đủ dữ liệu thật: có xu hướng giảm giá dần, đợt khuyến mãi (giá thấp
bất thường), đợt khan hàng (giá cao bất thường) và những ngày hết hàng.
Tên cửa hàng là tên giả định, không phải cửa hàng có thật.
"""
from __future__ import annotations

import random
from datetime import datetime, timedelta
from pathlib import Path

import pandas as pd

from .. import config
from .base import BaseCollector, PriceRecord

# (tên, hãng, cpu, ram, ssd, màn hình, giá gốc VND)
LAPTOPS = [
    ("Dell Inspiron 15 3530", "Dell", "Intel Core i5-1335U", 16, 512, 15.6, 16_490_000),
    ("Dell XPS 13 9340", "Dell", "Intel Core Ultra 7 155H", 16, 512, 13.4, 42_990_000),
    ("Asus Vivobook 15 X1504VA", "Asus", "Intel Core i5-1335U", 16, 512, 15.6, 14_990_000),
    ("Asus TUF Gaming F15 FX507", "Asus", "Intel Core i7-13620H", 16, 512, 15.6, 25_990_000),
    ("Acer Aspire 7 A715", "Acer", "Intel Core i5-12450H", 16, 512, 15.6, 17_490_000),
    ("Acer Nitro V 15 ANV15", "Acer", "Intel Core i5-13420H", 16, 512, 15.6, 21_990_000),
    ("Lenovo IdeaPad Slim 5 14", "Lenovo", "AMD Ryzen 7 7730U", 16, 512, 14.0, 17_990_000),
    ("Lenovo Legion 5 16IRX9", "Lenovo", "Intel Core i7-14650HX", 32, 1024, 16.0, 39_990_000),
    ("HP Pavilion 15 eg3000", "HP", "Intel Core i5-1335U", 16, 512, 15.6, 16_990_000),
    ("HP Victus 16 r0000", "HP", "Intel Core i5-13500H", 16, 512, 16.1, 24_490_000),
    ("MacBook Air M2 13 inch", "Apple", "Apple M2", 8, 256, 13.6, 24_990_000),
    ("MacBook Air M3 15 inch", "Apple", "Apple M3", 16, 512, 15.3, 37_990_000),
    ("MSI Modern 14 C13M", "MSI", "Intel Core i5-1335U", 16, 512, 14.0, 13_490_000),
    ("Gigabyte G5 MF5", "Gigabyte", "Intel Core i5-13500H", 16, 512, 15.6, 20_990_000),
]

# Cửa hàng giả định: (tên, hệ số giá trung bình so với giá gốc)
SHOPS = [("TechZone", 1.00), ("LaptopWorld", 0.98), ("DigiMart", 1.03)]


def _round_price(x: float) -> int:
    return int(round(x / 10_000) * 10_000)


def generate_dataset(days: int = 120, seed: int = 42, end: datetime | None = None) -> pd.DataFrame:
    """Tạo DataFrame lịch sử giá theo ngày cho mọi laptop tại mọi cửa hàng."""
    rng = random.Random(seed)
    end = (end or datetime.now()).replace(hour=9, minute=0, second=0, microsecond=0)
    start = end - timedelta(days=days - 1)
    rows = []
    for name, brand, cpu, ram, ssd, screen, base in LAPTOPS:
        for shop, shop_factor in SHOPS:
            if rng.random() < 0.08:  # một vài sản phẩm không bán ở mọi cửa hàng
                continue
            level = base * shop_factor * rng.uniform(0.98, 1.02)
            drift = rng.uniform(-0.0012, 0.0002)  # xu hướng giảm nhẹ theo ngày
            # Đợt khuyến mãi và đợt khan hàng (ngày bắt đầu, số ngày, hệ số)
            events = []
            lo, hi = min(5, days - 1), max(min(5, days - 1), days - 6)
            for _ in range(rng.randint(1, 2)):
                events.append((rng.randint(lo, hi), rng.randint(3, 6), rng.uniform(0.80, 0.88)))
            if rng.random() < 0.35:
                events.append((rng.randint(lo, hi), rng.randint(2, 4), rng.uniform(1.12, 1.18)))
            # Một số sản phẩm đang khuyến mãi / tăng giá ở thời điểm hiện tại
            r = rng.random()
            if r < 0.15:
                events.append((days - rng.randint(1, 3), 5, rng.uniform(0.82, 0.88)))
            elif r < 0.22:
                events.append((days - rng.randint(1, 2), 5, rng.uniform(1.12, 1.16)))
            out_start = rng.randint(0, days) if rng.random() < 0.3 else -99
            slug = name.lower().replace(" ", "-")
            for d in range(days):
                level *= 1 + drift + rng.gauss(0, 0.004)
                factor = 1.0
                for s, length, f in events:
                    if s <= d < s + length:
                        factor = f
                price = _round_price(level * factor)
                rows.append({
                    "product": name, "brand": brand, "cpu": cpu, "ram_gb": ram,
                    "storage_gb": ssd, "screen_inch": screen, "source": shop,
                    "price": price,
                    "in_stock": int(not (out_start <= d < out_start + 4)),
                    "collected_at": (start + timedelta(days=d)).isoformat(timespec="seconds"),
                    "url": f"https://{shop.lower()}.example/laptop/{slug}",
                })
    return pd.DataFrame(rows)


def write_sample_csv(path: str | Path | None = None, **kwargs) -> Path:
    path = Path(path) if path else config.SAMPLE_DIR / "laptop_prices_sample.csv"
    path.parent.mkdir(parents=True, exist_ok=True)
    generate_dataset(**kwargs).to_csv(path, index=False, encoding="utf-8")
    return path


class SampleCollector(BaseCollector):
    """Collector trả về dữ liệu mẫu, dùng cho demo và kiểm thử."""

    kind = "sample"

    def __init__(self, days: int = 120, seed: int = 42):
        super().__init__("sample")
        self.days, self.seed = days, seed

    def collect(self) -> list[PriceRecord]:
        df = generate_dataset(days=self.days, seed=self.seed)
        return [
            PriceRecord(product=r["product"], source=r["source"], price=float(r["price"]),
                        collected_at=datetime.fromisoformat(r["collected_at"]), url=r["url"],
                        in_stock=bool(r["in_stock"]), brand=r["brand"], cpu=r["cpu"],
                        ram_gb=int(r["ram_gb"]), storage_gb=int(r["storage_gb"]),
                        screen_inch=float(r["screen_inch"]))
            for r in df.to_dict("records")
        ]
