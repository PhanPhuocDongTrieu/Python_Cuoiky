from laptop_tracker.database import Database


def make_db():
    return Database(":memory:")


def test_upsert_is_idempotent():
    db = make_db()
    a = db.upsert_product("Dell XPS 13", brand="Dell")
    b = db.upsert_product("Dell XPS 13", ram_gb=16)
    assert a == b
    row = db.products().iloc[0]
    assert row["brand"] == "Dell" and row["ram_gb"] == 16


def test_price_history_and_latest():
    db = make_db()
    pid = db.upsert_product("Asus Vivobook 15", brand="Asus")
    s1 = db.upsert_source("Shop A")
    s2 = db.upsert_source("Shop B")
    l1 = db.upsert_listing(pid, s1)
    l2 = db.upsert_listing(pid, s2)
    db.add_price(l1, 15_000_000, collected_at="2026-01-01T08:00:00")
    db.add_price(l1, 14_500_000, collected_at="2026-01-02T08:00:00")
    db.add_price(l2, 15_200_000, collected_at="2026-01-02T08:00:00")
    db.commit()

    hist = db.history(product_id=pid)
    assert len(hist) == 3

    latest = db.latest_prices()
    assert len(latest) == 2
    assert latest.iloc[0]["price"] == 14_500_000  # sắp theo giá tăng dần


def test_duplicate_timestamp_is_ignored():
    db = make_db()
    pid = db.upsert_product("HP 15")
    lid = db.upsert_listing(pid, db.upsert_source("Shop A"))
    assert db.add_price(lid, 10_000_000, collected_at="2026-01-01T08:00:00") is True
    assert db.add_price(lid, 10_000_000, collected_at="2026-01-01T08:00:00") is False


def test_invalid_price_rejected():
    db = make_db()
    lid = db.upsert_listing(db.upsert_product("X"), db.upsert_source("S"))
    try:
        db.add_price(lid, 0)
    except ValueError:
        pass
    else:
        raise AssertionError("phải báo lỗi giá <= 0")
