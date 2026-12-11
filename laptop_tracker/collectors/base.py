"""Định nghĩa chung cho mọi bộ thu thập giá (collector)."""
from __future__ import annotations

import re
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime


@dataclass
class PriceRecord:
    """Một lần ghi nhận giá của 1 sản phẩm tại 1 nguồn."""

    product: str
    source: str
    price: float
    collected_at: datetime = field(default_factory=datetime.now)
    url: str | None = None
    in_stock: bool = True
    brand: str | None = None
    cpu: str | None = None
    ram_gb: int | None = None
    storage_gb: int | None = None
    screen_inch: float | None = None


class BaseCollector(ABC):
    """Mọi collector đều trả về danh sách PriceRecord."""

    #: loại nguồn lưu vào bảng sources: website | dataset | sample
    kind: str = "website"

    def __init__(self, name: str, base_url: str | None = None):
        self.name = name
        self.base_url = base_url

    @abstractmethod
    def collect(self) -> list[PriceRecord]:
        """Thu thập và trả về các bản ghi giá."""


# ---------------------------------------------------------------- tiện ích
_DIGITS = re.compile(r"\d+")


def parse_price(text: str | float | int | None) -> float | None:
    """Chuyển chuỗi giá kiểu Việt Nam sang số.

    >>> parse_price("15.990.000₫")
    15990000.0
    >>> parse_price("Giá: 15,990,000 đ")
    15990000.0
    >>> parse_price("Liên hệ") is None
    True
    """
    if text is None:
        return None
    if isinstance(text, (int, float)):
        return float(text) if text > 0 else None
    digits = "".join(_DIGITS.findall(str(text)))
    if not digits:
        return None
    value = float(digits)
    return value if value > 0 else None


_BRANDS = ["Apple", "Asus", "Acer", "Dell", "HP", "Lenovo", "MSI", "Gigabyte", "LG", "Samsung", "Huawei"]


def guess_brand(name: str) -> str | None:
    """Đoán hãng từ tên sản phẩm."""
    low = name.lower()
    if "macbook" in low:
        return "Apple"
    for b in _BRANDS:
        if re.search(rf"\b{b.lower()}\b", low):
            return b
    return None


def parse_specs(text: str) -> dict:
    """Trích RAM / SSD / màn hình từ tên hoặc mô tả: '16GB', '512GB SSD', '15.6 inch'."""
    specs: dict = {}
    low = text.lower()
    ram = re.search(r"(\d{1,2})\s*gb\s*(?:ram|ddr|lpddr|/)", low)
    if ram:
        specs["ram_gb"] = int(ram.group(1))
    ssd = re.search(r"(\d+)\s*(gb|tb)\s*(?:ssd|nvme)", low)
    if ssd:
        size = int(ssd.group(1))
        specs["storage_gb"] = size * 1024 if ssd.group(2) == "tb" else size
    scr = re.search(r"(\d{2}(?:\.\d)?)\s*(?:inch|\"|”)", low)
    if scr:
        specs["screen_inch"] = float(scr.group(1))
    return specs
