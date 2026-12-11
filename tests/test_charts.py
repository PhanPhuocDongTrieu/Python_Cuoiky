from laptop_tracker import charts
from laptop_tracker.compare import compare_sources
from laptop_tracker.search import product_overview


def test_vnd_format():
    assert charts.vnd(15990000) == "15.990.000 ₫"


def test_plotly_figures_build(sample_db):
    pid = sample_db.get_product_id("Dell XPS 13 9340")
    hist = sample_db.history(product_id=pid)
    fig = charts.price_history_figure(hist, show_ma=True)
    names = {t.name for t in fig.data}
    assert "Giá tốt nhất" in names
    assert {"Giá thấp", "Giá cao"} & names  # có đánh dấu điểm bất thường
    assert charts.compare_bar_figure(compare_sources(sample_db, pid)).data
    assert charts.brand_price_figure(product_overview(sample_db)).data
    assert len(charts.market_trend_figure(sample_db.history()).data) == 2


def test_save_png(sample_db, tmp_path):
    hist = sample_db.history(product_id=1)
    out = charts.save_history_png(hist, tmp_path / "x.png", "test")
    assert out.exists() and out.stat().st_size > 10_000
