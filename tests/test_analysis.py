from conftest import add_series

from laptop_tracker import analysis


def test_price_level():
    assert analysis.price_level(10, 10, 20) == "Giá tốt"
    assert analysis.price_level(15, 10, 20) == "Bình thường"
    assert analysis.price_level(20, 10, 20) == "Giá cao"
    assert analysis.price_level(10, 10, 10) == "Ổn định"


def test_product_stats(db):
    pid = add_series(db, "Dell A", "Shop", [100, 120, 80, 110])
    st = analysis.product_stats(db, pid).iloc[0]
    assert (st["min"], st["max"], st["current"], st["first"]) == (80, 120, 110, 100)
    assert st["change_pct"] == 10.0
    assert st["n_points"] == 4


def test_detects_sudden_drop_and_spike(db):
    stable = [20_000_000 + (i % 3) * 50_000 for i in range(14)]
    add_series(db, "Dell Drop", "Shop", stable + [17_000_000])   # giảm ~15%
    add_series(db, "Dell Spike", "Shop", stable + [23_500_000])  # tăng ~17%
    add_series(db, "Dell Flat", "Shop", stable + [20_050_000])   # bình thường

    al = analysis.current_alerts(db).set_index("product")
    assert al.loc["Dell Drop", "kind"] == analysis.LOW
    assert "thấp nhất từ trước tới nay" in al.loc["Dell Drop", "reason"]
    assert al.loc["Dell Spike", "kind"] == analysis.HIGH
    assert "Dell Flat" not in al.index

    an = analysis.detect_anomalies(db.history())
    assert set(an["product"]) == {"Dell Drop", "Dell Spike"}


def test_daily_best_price_picks_cheapest_source(db):
    add_series(db, "HP X", "A", [100, 90])
    add_series(db, "HP X", "B", [95, 99])
    best = analysis.daily_best_price(db.history())
    assert list(best["best_price"]) == [95, 90]
    assert list(best["source"]) == ["B", "A"]


def test_sample_data_contains_anomalies(sample_db):
    an = analysis.detect_anomalies(sample_db.history())
    kinds = set(an["kind"])
    assert analysis.LOW in kinds and analysis.HIGH in kinds
    summary = analysis.market_summary(sample_db)
    assert summary["products"] == 14
    deals = analysis.best_deals(sample_db, top=5)
    assert len(deals) == 5 and deals["position_pct"].is_monotonic_increasing
