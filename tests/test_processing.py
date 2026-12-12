"""Kiểm thử các hàm xử lý dữ liệu:  python -m pytest -q"""
from src.collectors import TgddCollector
from src.processing import (clean_items, extract_model_code, is_laptop, parse_cpu, parse_ram_storage,
                            parse_screen)


def test_parse_cpu():
    assert parse_cpu("Asus Vivobook 14 X1404VA Core 3 100U (EB2385W)") == "Intel Core 3"
    assert parse_cpu("Dell Vostro 15 V3530 i7 1355U (80GG91)") == "Intel Core i7"
    assert parse_cpu("Acer Swift Air 14 SFA14-I31-54A2 Core 5-320") == "Intel Core 5"
    assert parse_cpu("Lenovo Yoga 7 2-in-1 14IPH11 U5 322 (83TC002KVN)") == "Intel Core Ultra 5"
    assert parse_cpu("Asus Zenbook 14 UM3406GA R7 AI 445 (QD073WS)") == "AMD Ryzen AI"
    assert parse_cpu("HP 15 fc0023AU R5 7520U (D0BH1PA)") == "AMD Ryzen 5"
    assert parse_cpu("MacBook Air 13 M5 10CPU/10GPU/24GB/1TB") == "Apple M5"


def test_ram_storage_screen():
    assert parse_ram_storage("MacBook Air 13 inch M5 16GB/512GB") == (16, 512)
    assert parse_ram_storage("Laptop i3-1115G4/8GB/128SSD 14 RAM 8 GB SSD 256 GB") == (8, 256)
    assert parse_ram_storage("MacBook Air 13 M5 10CPU/10GPU/24GB/1TB/35W") == (24, 1024)
    assert parse_screen('Laptop Asus 15.6"HD') == 15.6
    assert parse_screen("HP ProBook 465 16 inch G11") == 16.0


def test_model_code_matches_across_sources():
    tgdd = "Asus Vivobook 14 X1404VA Core 3 100U (EB2385W)"
    fpt = "Asus Vivobook 14 X1404VA-EB2385W i3 100U"
    assert extract_model_code(tgdd) == extract_model_code(fpt) == "EB2385W"
    assert extract_model_code("Dell 15 DC15255 R5 7530U (DC5R5973W1-2Y)") == "DC5R5973W1"
    assert extract_model_code("MSI Modern 15 F1MG-1264VN Core 5 120U") == "1264VN"


def test_is_laptop_filters_accessories():
    assert is_laptop("Laptop Dell Inspiron 15 i5 16GB 512GB SSD")
    assert not is_laptop("Balo laptop chống sốc 15.6 inch")
    assert not is_laptop("Sạc laptop Dell 65W")
    assert not is_laptop("Chuột không dây Logitech")


def test_clean_items_pipeline():
    raw = [
        {"source": "tiki", "external_id": "1", "name": "Laptop HP 15 i5 1334U 16GB 512GB - Hàng chính hãng",
         "brand": "HP", "price": 15_990_000, "original_price": 14_000_000, "url": "", "image_url": "", "keyword": "k"},
        {"source": "tiki", "external_id": "2", "name": "Balo laptop", "brand": None, "price": 300_000,
         "original_price": None, "url": "", "image_url": "", "keyword": "k"},
        {"source": "tiki", "external_id": "1", "name": "dup", "brand": "HP", "price": 1, "original_price": 1,
         "url": "", "image_url": "", "keyword": "k"},
    ]
    df = clean_items(raw)
    assert len(df) == 1
    row = df.iloc[0]
    assert row["name"] == "Laptop HP 15 i5 1334U 16GB 512GB"
    assert row["original_price"] == row["price"]          # giá gốc < giá bán -> sửa lại
    assert (row["cpu"], row["ram_gb"], row["storage_gb"]) == ("Intel Core i5", 16, 512)


def test_tgdd_parser():
    html = """
    <div data-product-code="0220042104187">
      <a title="Asus Vivobook 14 X1404VA Core 3 100U (EB2385W)" href="/laptop/asus-vivobook-14">x</a>
      <a class="flex-wrap" href="#"><div>14 inch</div><div>RAM 8 GB</div><div>SSD 256 GB</div></a>
      <a class="text-red-7"><span>15.040.000đ</span></a><div>16.490.000đ</div><span>-8%</span>
    </div>"""
    items = TgddCollector().parse_cards(html, "laptop asus")
    assert len(items) == 1
    it = items[0]
    assert (it["price"], it["original_price"]) == (15_040_000, 16_490_000)
    assert it["specs_text"] == "14 inch RAM 8 GB SSD 256 GB"
    df = clean_items(items)
    assert (df.iloc[0]["ram_gb"], df.iloc[0]["storage_gb"], df.iloc[0]["model_code"]) == (8, 256, "EB2385W")


def test_macbook_without_screen_size_does_not_crash():
    raw = [{"source": "fptshop", "external_id": "m1", "name": "MacBook Air M4 16GB/256GB", "brand": "Apple",
            "price": 25_000_000, "original_price": 27_000_000, "url": "", "image_url": "", "keyword": "macbook"},
           {"source": "fptshop", "external_id": "m2", "name": "MacBook Pro M5", "brand": "Apple",
            "price": 45_000_000, "original_price": None, "url": "", "image_url": "", "keyword": "macbook"}]
    df = clean_items(raw)                       # trước đây: ValueError cannot convert float NaN to integer
    assert df.iloc[0]["model_code"] == "MBAIR-?-M4-16G-256G"
    assert df["model_code"].isna().iloc[1]


def test_cpu_family_is_not_model_code():
    assert extract_model_code("Acer Swift 14 AI SF14-51-53P9 Ultra5 226V") != "ULTRA5"


def test_recrawl_keeps_user_edits(tmp_path, monkeypatch):
    from src import config, db
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "t.db")
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    db.init_db()
    data = {"name": "Laptop A", "brand": "Asus", "model_code": None, "cpu": "Khác"}
    with db.get_conn() as conn:
        pid = db.upsert_product(conn, "tiki", "1", data, "2026-12-01 00:00:00")
    db.update_product(pid, model_code="ABC123", cpu="Intel Core i5")       # người dùng sửa tay
    with db.get_conn() as conn:                                            # thu thập lại
        db.upsert_product(conn, "tiki", "1", {**data, "name": "Laptop A v2"}, "2026-12-02 00:00:00")
        row = conn.execute("SELECT name, model_code, cpu FROM products WHERE id = ?", (pid,)).fetchone()
    assert tuple(row) == ("Laptop A v2", "ABC123", "Intel Core i5")
