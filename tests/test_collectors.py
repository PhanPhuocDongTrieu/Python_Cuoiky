from pathlib import Path

from laptop_tracker.collector_service import import_csv, run_collector, seed_sample
from laptop_tracker.collectors import (
    WebCollector, generate_dataset, guess_brand, parse_price, parse_specs,
)
from laptop_tracker.database import Database

FIXTURE = Path(__file__).parent / "fixtures" / "shop_page.html"
SELECTORS = {
    "item": ".product-item", "name": ".product-name", "price": ".price-current",
    "link": "a.product-link", "out_of_stock": ".sold-out",
}


def test_parse_price_vietnamese_formats():
    assert parse_price("15.990.000₫") == 15_990_000
    assert parse_price("15,990,000 đ") == 15_990_000
    assert parse_price("Liên hệ") is None
    assert parse_price(0) is None


def test_parse_specs_and_brand():
    s = parse_specs("Intel i5 / 16GB RAM / 1TB SSD / 15.6 inch")
    assert s == {"ram_gb": 16, "storage_gb": 1024, "screen_inch": 15.6}
    assert guess_brand("MacBook Air M2") == "Apple"
    assert guess_brand("Lenovo Legion 5") == "Lenovo"


def test_web_collector_parses_local_html():
    c = WebCollector("DemoShop", [str(FIXTURE)], SELECTORS, base_url="https://demo.example")
    recs = c.collect()
    names = [r.product for r in recs]
    assert len(recs) == 4  # sản phẩm "Liên hệ" bị bỏ qua
    assert "HP Victus 16 r0000" not in names
    dell = next(r for r in recs if r.product.startswith("Dell"))
    assert dell.price == 15_790_000  # lấy giá hiện tại, không lấy giá cũ
    assert dell.url == "https://demo.example/laptop/dell-inspiron-15-3530"
    assert dell.ram_gb == 16 and dell.storage_gb == 512
    legion = next(r for r in recs if "Legion" in r.product)
    assert legion.in_stock is False


def test_csv_import_roundtrip(tmp_path):
    csv = tmp_path / "prices.csv"
    generate_dataset(days=5, seed=1).to_csv(csv, index=False)
    db = Database(":memory:")
    res = import_csv(db, csv)
    assert res.received == res.inserted > 0
    # nhập lại không bị trùng
    assert import_csv(db, csv).inserted == 0
    assert db.counts()["sources"] == 3


def test_seed_sample_and_web_into_same_db():
    db = Database(":memory:")
    seed_sample(db, days=10)
    run_collector(db, WebCollector("DemoShop", [str(FIXTURE)], SELECTORS))
    latest = db.latest_prices()
    dell = latest[latest["product"] == "Dell Inspiron 15 3530"]
    assert "DemoShop" in set(dell["source"])
    assert len(dell) >= 2
