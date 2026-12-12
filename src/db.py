"""Tầng truy cập CSDL SQLite: khởi tạo schema, CRUD và các truy vấn trả về DataFrame."""
from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from datetime import datetime

import pandas as pd

from . import config


def now_str() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


@contextmanager
def get_conn():
    """Mở kết nối, tự commit khi thành công / rollback khi lỗi, luôn đóng kết nối."""
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(config.DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db() -> None:
    """Tạo bảng (nếu chưa có) và nạp từ khóa mặc định."""
    with get_conn() as conn:
        conn.executescript(config.SCHEMA_PATH.read_text(encoding="utf-8"))
        if conn.execute("SELECT COUNT(*) FROM keywords").fetchone()[0] == 0:
            conn.executemany(
                "INSERT INTO keywords (keyword) VALUES (?)",
                [(k,) for k in config.DEFAULT_KEYWORDS],
            )


def query_df(sql: str, params: tuple | list = ()) -> pd.DataFrame:
    with get_conn() as conn:
        return pd.read_sql_query(sql, conn, params=params)


def source_id(conn, code: str) -> int:
    row = conn.execute("SELECT id FROM sources WHERE code = ?", (code,)).fetchone()
    if row is None:
        raise ValueError(f"Không có nguồn '{code}'")
    return row["id"]


# ---------------------------------------------------------------- products
PRODUCT_FIELDS = (
    "name", "brand", "model_code", "cpu", "ram_gb", "storage_gb",
    "screen_inch", "url", "image_url", "keyword",
)
# Các trường người dùng có thể sửa tay: khi thu thập lại chỉ điền nếu đang trống (không ghi đè)
USER_EDITABLE = {"brand", "model_code", "cpu", "ram_gb", "storage_gb", "screen_inch"}


def upsert_product(conn, source_code: str, external_id: str, data: dict, seen_at: str) -> int:
    """Thêm sản phẩm mới hoặc cập nhật thông tin nếu đã tồn tại. Trả về product_id."""
    sid = source_id(conn, source_code)
    row = conn.execute(
        "SELECT id FROM products WHERE source_id = ? AND external_id = ?",
        (sid, external_id),
    ).fetchone()
    values = [data.get(f) for f in PRODUCT_FIELDS]
    if row:
        sets = ", ".join(f"{f} = COALESCE({f}, ?)" if f in USER_EDITABLE else f"{f} = ?"
                         for f in PRODUCT_FIELDS)
        conn.execute(
            f"UPDATE products SET {sets}, last_seen = ? WHERE id = ?",
            (*values, seen_at, row["id"]),
        )
        return row["id"]
    cols = ", ".join(PRODUCT_FIELDS)
    marks = ", ".join("?" for _ in PRODUCT_FIELDS)
    cur = conn.execute(
        f"INSERT INTO products (source_id, external_id, {cols}, first_seen, last_seen) "
        f"VALUES (?, ?, {marks}, ?, ?)",
        (sid, external_id, *values, seen_at, seen_at),
    )
    return cur.lastrowid


def add_manual_product(name: str, brand: str | None, url: str | None, note: str | None,
                       specs: dict, price: int, original_price: int | None) -> int:
    """Thêm sản phẩm do người dùng nhập tay (VD: giá ở cửa hàng ngoài)."""
    seen = now_str()
    with get_conn() as conn:
        ext_id = f"manual-{datetime.now().strftime('%Y%m%d%H%M%S%f')}"
        data = {"name": name, "brand": brand, "url": url, "keyword": None, **specs}
        pid = upsert_product(conn, "manual", ext_id, data, seen)
        conn.execute("UPDATE products SET note = ? WHERE id = ?", (note, pid))
        insert_price(conn, pid, price, original_price, seen, origin="manual", skip_if_same=False)
        return pid


def update_product(product_id: int, **fields) -> None:
    allowed = {"name", "brand", "model_code", "cpu", "ram_gb", "storage_gb",
               "screen_inch", "note", "is_tracked"}
    fields = {k: v for k, v in fields.items() if k in allowed}
    if not fields:
        return
    sets = ", ".join(f"{k} = ?" for k in fields)
    with get_conn() as conn:
        conn.execute(f"UPDATE products SET {sets} WHERE id = ?", (*fields.values(), product_id))


def delete_product(product_id: int) -> None:
    with get_conn() as conn:
        conn.execute("DELETE FROM products WHERE id = ?", (product_id,))


# ----------------------------------------------------------- price history
def insert_price(conn, product_id: int, price: int, original_price: int | None,
                 collected_at: str, origin: str = "crawl", skip_if_same: bool = True) -> bool:
    """Ghi 1 điểm giá. Bỏ qua nếu cùng ngày đã có bản ghi cùng giá (tránh trùng khi bấm thu thập nhiều lần)."""
    if skip_if_same:
        last = conn.execute(
            "SELECT price, collected_at FROM price_history WHERE product_id = ? "
            "ORDER BY collected_at DESC, id DESC LIMIT 1",
            (product_id,),
        ).fetchone()
        if last and last["price"] == price and last["collected_at"][:10] == collected_at[:10]:
            return False
    discount = None
    if original_price and original_price > price:
        discount = round((original_price - price) / original_price * 100, 2)
    conn.execute(
        "INSERT INTO price_history (product_id, price, original_price, discount_pct, collected_at, origin) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (product_id, int(price), original_price, discount, collected_at, origin),
    )
    return True


def add_price_record(product_id: int, price: int, original_price: int | None,
                     collected_at: str | None = None) -> None:
    with get_conn() as conn:
        insert_price(conn, product_id, price, original_price,
                     collected_at or now_str(), origin="manual", skip_if_same=False)


def update_price_record(record_id: int, price: int, original_price: int | None) -> None:
    discount = None
    if original_price and original_price > price:
        discount = round((original_price - price) / original_price * 100, 2)
    with get_conn() as conn:
        conn.execute(
            "UPDATE price_history SET price = ?, original_price = ?, discount_pct = ? WHERE id = ?",
            (price, original_price, discount, record_id),
        )


def delete_price_record(record_id: int) -> None:
    with get_conn() as conn:
        conn.execute("DELETE FROM price_history WHERE id = ?", (record_id,))


def delete_simulated_history() -> int:
    with get_conn() as conn:
        return conn.execute("DELETE FROM price_history WHERE origin = 'simulated'").rowcount


# ---------------------------------------------------------------- keywords
def add_keyword(keyword: str, max_items: int = 40) -> None:
    with get_conn() as conn:
        conn.execute("INSERT INTO keywords (keyword, max_items) VALUES (?, ?)",
                     (keyword.strip().lower(), max_items))


def update_keyword(keyword_id: int, keyword: str, max_items: int, active: bool) -> None:
    with get_conn() as conn:
        conn.execute("UPDATE keywords SET keyword = ?, max_items = ?, active = ? WHERE id = ?",
                     (keyword.strip().lower(), max_items, int(active), keyword_id))


def delete_keyword(keyword_id: int) -> None:
    with get_conn() as conn:
        conn.execute("DELETE FROM keywords WHERE id = ?", (keyword_id,))


def get_keywords(active_only: bool = False) -> pd.DataFrame:
    sql = "SELECT * FROM keywords" + (" WHERE active = 1" if active_only else "") + " ORDER BY keyword"
    return query_df(sql)


# ------------------------------------------------------------------ alerts
def add_alert(product_id: int, target_price: int, note: str | None) -> None:
    with get_conn() as conn:
        conn.execute("INSERT INTO price_alerts (product_id, target_price, note) VALUES (?, ?, ?)",
                     (product_id, target_price, note))


def update_alert(alert_id: int, target_price: int, note: str | None) -> None:
    with get_conn() as conn:
        conn.execute("UPDATE price_alerts SET target_price = ?, note = ? WHERE id = ?",
                     (target_price, note, alert_id))


def delete_alert(alert_id: int) -> None:
    with get_conn() as conn:
        conn.execute("DELETE FROM price_alerts WHERE id = ?", (alert_id,))


# ------------------------------------------------------------------- logs
def log_crawl(started_at: str, source_code: str, keyword: str, found: int, saved: int,
              status: str, message: str | None = None) -> None:
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO crawl_logs (started_at, finished_at, source_code, keyword, items_found, "
            "items_saved, status, message) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (started_at, now_str(), source_code, keyword, found, saved, status, message),
        )


# --------------------------------------------------------- read (DataFrame)
def load_latest() -> pd.DataFrame:
    """Giá mới nhất của mọi sản phẩm (dùng view v_latest_price)."""
    df = query_df("SELECT * FROM v_latest_price")
    if not df.empty:
        df["collected_at"] = pd.to_datetime(df["collected_at"])
    return df


def load_history(include_simulated: bool = True) -> pd.DataFrame:
    sql = (
        "SELECT h.id AS record_id, h.product_id, h.price, h.original_price, h.discount_pct, "
        "h.collected_at, h.origin, p.name, p.brand, p.model_code, s.code AS source_code, "
        "s.name AS source_name "
        "FROM price_history h JOIN products p ON p.id = h.product_id "
        "JOIN sources s ON s.id = p.source_id"
    )
    if not include_simulated:
        sql += " WHERE h.origin != 'simulated'"
    df = query_df(sql + " ORDER BY h.collected_at")
    if not df.empty:
        df["collected_at"] = pd.to_datetime(df["collected_at"])
    return df


def load_alerts() -> pd.DataFrame:
    return query_df(
        "SELECT a.id, a.product_id, a.target_price, a.note, a.created_at, "
        "v.name, v.source_name, v.price AS current_price, v.url "
        "FROM price_alerts a JOIN v_latest_price v ON v.id = a.product_id ORDER BY a.created_at DESC"
    )


def load_logs(limit: int = 200) -> pd.DataFrame:
    return query_df("SELECT * FROM crawl_logs ORDER BY id DESC LIMIT ?", (limit,))


def load_sources() -> pd.DataFrame:
    return query_df("SELECT * FROM sources ORDER BY id")
