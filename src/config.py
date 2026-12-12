"""Cấu hình chung của ứng dụng."""
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
DB_PATH = DATA_DIR / "price_tracker.db"
SCHEMA_PATH = BASE_DIR / "schema.sql"
WEB_SOURCES_FILE = BASE_DIR / "config" / "sources.json"   # website thu thập theo CSS selector
EXPORT_DIR = DATA_DIR / "exports"
REAL_DATASET = DATA_DIR / "laptop_price_history_real.csv"   # dataset giá thật, nạp tự động khi CSDL trống

# HTTP
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/130.0 Safari/537.36"
)
REQUEST_TIMEOUT = (5, 15)  # giây: (kết nối, đọc dữ liệu)
REQUEST_DELAY = 1.0        # nghỉ giữa các request để không gây tải cho website

# Khoảng giá hợp lệ của một chiếc laptop (VND) – ngoài khoảng này coi là phụ kiện/dữ liệu lỗi
MIN_LAPTOP_PRICE = 3_000_000
MAX_LAPTOP_PRICE = 200_000_000

# Từ khóa mặc định khi khởi tạo CSDL
DEFAULT_KEYWORDS = [
    "laptop asus",
    "laptop dell",
    "laptop hp",
    "laptop lenovo",
    "laptop acer",
    "laptop msi",
    "macbook",
]

# Ngưỡng phân tích
DROP_ALERT_PCT = -5.0      # giảm >= 5% so với lần trước -> "giảm mạnh"
BASELINE_WINDOW = 14       # "mức giá thường" = trung vị 14 lần ghi nhận TRƯỚC đó
BASELINE_DEV_PCT = 10.0    # lệch >= 10% so với mức thường -> điểm giá thấp/cao bất thường
ZSCORE_THRESHOLD = 2.0     # |z| >= 2 so với lịch sử của chính sản phẩm -> bất thường
