"""Thu thập giá từ dataset (file CSV)."""
from __future__ import annotations

from pathlib import Path

import pandas as pd

from .base import BaseCollector, PriceRecord, guess_brand, parse_price

REQUIRED = {"product", "source", "price", "collected_at"}
OPTIONAL_INT = ("ram_gb", "storage_gb")


class CsvCollector(BaseCollector):
    """Đọc file CSV có các cột tối thiểu: product, source, price, collected_at.

    Cột tuỳ chọn: url, in_stock, brand, cpu, ram_gb, storage_gb, screen_inch.
    Mỗi dòng có thể thuộc một nguồn (source) khác nhau, nên một file CSV
    có thể chứa giá của nhiều cửa hàng.
    """

    kind = "dataset"

    def __init__(self, path: str | Path, name: str | None = None):
        self.path = Path(path)
        super().__init__(name or self.path.stem)

    def collect(self) -> list[PriceRecord]:
        df = pd.read_csv(self.path)
        df.columns = [c.strip().lower() for c in df.columns]
        missing = REQUIRED - set(df.columns)
        if missing:
            raise ValueError(f"{self.path.name} thiếu cột: {', '.join(sorted(missing))}")

        df["price"] = df["price"].map(parse_price)
        df["collected_at"] = pd.to_datetime(df["collected_at"], errors="coerce")
        df = df.dropna(subset=["product", "source", "price", "collected_at"])

        records: list[PriceRecord] = []
        for row in df.to_dict("records"):
            name = str(row["product"]).strip()
            rec = PriceRecord(
                product=name,
                source=str(row["source"]).strip(),
                price=float(row["price"]),
                collected_at=row["collected_at"].to_pydatetime(),
                url=_clean(row.get("url")),
                in_stock=_to_bool(row.get("in_stock", True)),
                brand=_clean(row.get("brand")) or guess_brand(name),
                cpu=_clean(row.get("cpu")),
                screen_inch=_to_float(row.get("screen_inch")),
            )
            for col in OPTIONAL_INT:
                val = _to_float(row.get(col))
                setattr(rec, col, int(val) if val is not None else None)
            records.append(rec)
        return records


def _clean(v):
    if v is None or (isinstance(v, float) and pd.isna(v)):
        return None
    s = str(v).strip()
    return s or None


def _to_float(v):
    try:
        f = float(v)
        return None if pd.isna(f) else f
    except (TypeError, ValueError):
        return None


def _to_bool(v) -> bool:
    if isinstance(v, str):
        return v.strip().lower() not in {"0", "false", "no", "het hang", "hết hàng", ""}
    if v is None or (isinstance(v, float) and pd.isna(v)):
        return True
    return bool(v)
