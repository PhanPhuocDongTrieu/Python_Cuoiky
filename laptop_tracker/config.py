"""Cấu hình chung của hệ thống theo dõi giá laptop."""
from __future__ import annotations

import os
from pathlib import Path

# Thư mục gốc của dự án
BASE_DIR = Path(__file__).resolve().parent.parent

DATA_DIR = BASE_DIR / "data"
SAMPLE_DIR = DATA_DIR / "sample"
EXPORT_DIR = DATA_DIR / "exports"
CONFIG_DIR = BASE_DIR / "config"

# Đường dẫn CSDL SQLite, có thể đổi bằng biến môi trường LAPTOP_DB
DB_PATH = Path(os.getenv("LAPTOP_DB", DATA_DIR / "laptop_prices.db"))

# File cấu hình các website cần thu thập
SOURCES_FILE = CONFIG_DIR / "sources.json"

# Thu thập web
REQUEST_TIMEOUT = 15  # giây
REQUEST_DELAY = 2.0  # giây nghỉ giữa 2 request để không làm phiền website
USER_AGENT = "LaptopPriceTracker/1.0 (do an mon Python)"

# Phân tích / phát hiện giá bất thường
MOVING_AVG_WINDOW = 7  # số ngày tính trung bình trượt
ZSCORE_THRESHOLD = 2.0  # |z| >= ngưỡng thì coi là bất thường
DROP_ALERT_PCT = 10.0  # giảm >= 10% so với trung bình trượt -> cảnh báo giá thấp
RISE_ALERT_PCT = 10.0  # tăng >= 10% so với trung bình trượt -> cảnh báo giá cao

# Thu thập định kỳ (phút)
DEFAULT_INTERVAL_MINUTES = 60


def ensure_dirs() -> None:
    """Tạo các thư mục dữ liệu nếu chưa có."""
    for d in (DATA_DIR, SAMPLE_DIR, EXPORT_DIR):
        d.mkdir(parents=True, exist_ok=True)
