import pytest

from laptop_tracker.collector_service import seed_sample
from laptop_tracker.database import Database


@pytest.fixture
def db():
    d = Database(":memory:")
    yield d
    d.close()


@pytest.fixture(scope="module")
def sample_db():
    """CSDL nạp sẵn 120 ngày dữ liệu mẫu (dùng chung trong 1 module test)."""
    d = Database(":memory:")
    seed_sample(d, days=120, seed=42)
    yield d
    d.close()


def add_series(db: Database, product: str, source: str, prices: list[float], start_day: int = 1):
    """Tiện ích: thêm 1 chuỗi giá theo ngày cho (sản phẩm, nguồn)."""
    pid = db.upsert_product(product, brand=product.split()[0])
    lid = db.upsert_listing(pid, db.upsert_source(source))
    for i, p in enumerate(prices):
        db.add_price(lid, p, collected_at=f"2026-01-{start_day + i:02d}T09:00:00")
    db.commit()
    return pid
