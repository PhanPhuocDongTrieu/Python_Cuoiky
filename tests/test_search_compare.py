from conftest import add_series

from laptop_tracker.compare import cheapest_source_ranking, compare_sources, price_matrix
from laptop_tracker.search import find_product, normalize, search


def build(db):
    add_series(db, "Dell Inspiron 15", "Shop A", [15_000_000, 14_800_000])
    add_series(db, "Dell Inspiron 15", "Shop B", [15_200_000, 14_500_000])
    add_series(db, "Asus TUF Gaming F15", "Shop A", [25_000_000, 25_500_000])
    add_series(db, "MacBook Air M2", "Shop B", [24_000_000, 23_000_000])


def test_normalize_removes_vietnamese_accents():
    assert normalize("Máy tính Đẹp") == "may tinh dep"


def test_search_keyword_brand_and_price(db):
    build(db)
    assert list(search(db, keyword="dell")["product"]) == ["Dell Inspiron 15"]
    assert list(search(db, keyword="gaming asus")["product"]) == ["Asus TUF Gaming F15"]
    assert len(search(db, max_price=20_000_000)) == 1
    assert list(search(db, brand="DELL")["product"]) == ["Dell Inspiron 15"]
    assert search(db, brand="lenovo").empty
    res = search(db)  # sắp theo giá tốt nhất tăng dần
    assert res["best_price"].is_monotonic_increasing


def test_search_best_price_and_source(db):
    build(db)
    row = search(db, keyword="inspiron").iloc[0]
    assert row["best_price"] == 14_500_000
    assert row["best_source"] == "Shop B"
    assert row["n_sources"] == 2


def test_find_product(db):
    build(db)
    assert find_product(db, "macbook") == db.get_product_id("MacBook Air M2")
    assert find_product(db, "khong-ton-tai") is None


def test_compare_sources(db):
    pid = add_series(db, "HP 15", "Shop A", [10_000_000, 10_500_000])
    add_series(db, "HP 15", "Shop B", [11_000_000, 10_000_000])
    cmp = compare_sources(db, pid)
    assert list(cmp["source"]) == ["Shop B", "Shop A"]
    assert cmp.iloc[0]["is_best"] and cmp.iloc[0]["diff_vs_best"] == 0
    assert cmp.iloc[1]["diff_vs_best"] == 500_000
    assert cmp.iloc[1]["diff_pct"] == 5.0
    assert cmp.iloc[1]["min_price"] == 10_000_000


def test_price_matrix_and_ranking(db):
    build(db)
    m = price_matrix(db)
    assert m.loc["Dell Inspiron 15", "Rẻ nhất tại"] == "Shop B"
    rank = cheapest_source_ranking(db)
    assert rank.iloc[0]["source"] == "Shop B"
    assert rank.iloc[0]["cheapest_count"] == 2


def test_search_on_sample_data(sample_db):
    res = search(sample_db, keyword="macbook")
    assert len(res) == 2
    assert (res["n_sources"] >= 2).all()
