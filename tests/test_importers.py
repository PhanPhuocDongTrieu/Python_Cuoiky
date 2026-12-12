"""Kiểm thử phần gộp từ dự án laptop_tracker: website theo cấu hình, dataset CSV, phát hiện bất thường."""
from pathlib import Path

import pandas as pd
import pytest

from src import analysis, config, db
from src.importers import WebConfigCollector, export_history_csv, import_price_csv, parse_price
from src.processing import clean_items

ROOT = Path(__file__).resolve().parent.parent
FIXTURE = Path(__file__).parent / "fixtures" / "shop_page.html"
SAMPLE_CSV = ROOT / "data" / "sample" / "laptop_prices_sample.csv"
SELECTORS = {"item": ".product-item", "name": ".product-name", "price": ".price-current",
             "old_price": ".price-old", "link": "a.product-link", "out_of_stock": ".sold-out"}


@pytest.fixture
def temp_db(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "t.db")
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    db.init_db()
    return tmp_path


def test_parse_price_vietnamese_formats():
    assert parse_price("15.990.000₫") == 15_990_000
    assert parse_price("15,990,000 đ") == 15_990_000
    assert parse_price("Liên hệ") is None
    assert parse_price(0) is None


def test_web_config_collector_parses_local_html():
    c = WebConfigCollector("DemoShop", [str(FIXTURE)], SELECTORS, base_url="https://demo.example")
    raw = c.collect()
    names = [r["name"] for r in raw]
    assert "HP Victus 16 r0000" not in names            # "Liên hệ" -> không có giá
    assert not any("Legion" in n for n in names)        # hết hàng -> không ghi giá
    dell = next(r for r in raw if r["name"].startswith("Dell"))
    assert dell["price"] == 15_790_000                  # giá hiện tại, không lấy giá cũ
    assert dell["url"] == "https://demo.example/laptop/dell-inspiron-15-3530"
    clean = clean_items(raw).set_index("name")
    assert clean.loc["Dell Inspiron 15 3530", "ram_gb"] == 16
    assert clean.loc["Dell Inspiron 15 3530", "storage_gb"] == 512


def test_csv_import_is_idempotent_and_roundtrips(temp_db):
    first = import_price_csv(SAMPLE_CSV, origin="simulated")
    assert first["inserted"] == first["rows"] > 0
    assert import_price_csv(SAMPLE_CSV, origin="simulated")["inserted"] == 0   # nhập lại không trùng
    out = temp_db / "export.csv"
    assert export_history_csv(out, include_simulated=True) == first["inserted"]
    assert {"product", "source", "price", "collected_at"} <= set(pd.read_csv(out).columns)


def test_baseline_anomalies_ignore_short_promotions():
    prices = [20_000_000] * 15 + [17_000_000] + [20_000_000] * 3   # 1 ngày khuyến mãi rồi về giá cũ
    h = pd.DataFrame({"product_id": 1, "price": prices,
                      "collected_at": pd.date_range("2026-01-01", periods=len(prices))})
    an = analysis.detect_anomalies(h)
    assert list(an["kind"]) == [analysis.LOW_POINT]         # chỉ ngày giảm giá, không báo "giá cao" khi hết KM
    assert an.iloc[0]["pct_vs_base"] == -15.0
