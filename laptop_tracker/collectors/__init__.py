"""Các bộ thu thập giá: dataset CSV, website, dữ liệu mẫu."""
from .base import BaseCollector, PriceRecord, guess_brand, parse_price, parse_specs
from .csv_collector import CsvCollector
from .sample_generator import SampleCollector, generate_dataset, write_sample_csv
from .web_collector import WebCollector

__all__ = [
    "BaseCollector", "PriceRecord", "parse_price", "parse_specs", "guess_brand",
    "CsvCollector", "WebCollector", "SampleCollector", "generate_dataset", "write_sample_csv",
]
