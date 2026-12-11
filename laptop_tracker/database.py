"""Lớp truy cập cơ sở dữ liệu SQLite — lưu sản phẩm, nguồn và lịch sử giá."""
from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Iterator

import pandas as pd

from . import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS products (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT NOT NULL UNIQUE,
    brand       TEXT,
    cpu         TEXT,
    ram_gb      INTEGER,
    storage_gb  INTEGER,
    screen_inch REAL
);

CREATE TABLE IF NOT EXISTS sources (
    id       INTEGER PRIMARY KEY AUTOINCREMENT,
    name     TEXT NOT NULL UNIQUE,
    kind     TEXT NOT NULL DEFAULT 'website',   -- website | dataset | sample
    base_url TEXT
);

CREATE TABLE IF NOT EXISTS listings (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    product_id INTEGER NOT NULL REFERENCES products(id) ON DELETE CASCADE,
    source_id  INTEGER NOT NULL REFERENCES sources(id) ON DELETE CASCADE,
    url        TEXT,
    UNIQUE (product_id, source_id)
);

CREATE TABLE IF NOT EXISTS price_history (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    listing_id   INTEGER NOT NULL REFERENCES listings(id) ON DELETE CASCADE,
    price        REAL NOT NULL CHECK (price > 0),
    in_stock     INTEGER NOT NULL DEFAULT 1,
    collected_at TEXT NOT NULL,
    UNIQUE (listing_id, collected_at)
);

CREATE INDEX IF NOT EXISTS idx_history_listing_time
    ON price_history (listing_id, collected_at);
"""

# Truy vấn "phẳng" dùng chung: mỗi dòng là một lần ghi nhận giá
HISTORY_SQL = """
SELECT p.id   AS product_id,
       p.name AS product,
       p.brand, p.cpu, p.ram_gb, p.storage_gb, p.screen_inch,
       s.name AS source,
       l.url,
       h.price, h.in_stock, h.collected_at
FROM price_history h
JOIN listings l ON l.id = h.listing_id
JOIN products p ON p.id = l.product_id
JOIN sources  s ON s.id = l.source_id
"""


class Database:
    """Bao gói kết nối SQLite với các hàm thêm/đọc dữ liệu."""

    def __init__(self, path: str | Path | None = None):
        self.path = Path(path) if path else config.DB_PATH
        if str(self.path) != ":memory:":
            self.path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(self.path), check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON")
        self.init_schema()

    # ------------------------------------------------------------------ setup
    def init_schema(self) -> None:
        self.conn.executescript(SCHEMA)
        self.conn.commit()

    def close(self) -> None:
        self.conn.close()

    def __enter__(self) -> "Database":
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        try:
            yield self.conn
            self.conn.commit()
        except Exception:
            self.conn.rollback()
            raise

    # ------------------------------------------------------------------ ghi
    def upsert_product(self, name: str, brand: str | None = None, cpu: str | None = None,
                       ram_gb: int | None = None, storage_gb: int | None = None,
                       screen_inch: float | None = None) -> int:
        """Thêm sản phẩm (hoặc cập nhật thông số nếu đã có). Trả về id."""
        self.conn.execute(
            """INSERT INTO products (name, brand, cpu, ram_gb, storage_gb, screen_inch)
               VALUES (?, ?, ?, ?, ?, ?)
               ON CONFLICT(name) DO UPDATE SET
                   brand       = COALESCE(excluded.brand, brand),
                   cpu         = COALESCE(excluded.cpu, cpu),
                   ram_gb      = COALESCE(excluded.ram_gb, ram_gb),
                   storage_gb  = COALESCE(excluded.storage_gb, storage_gb),
                   screen_inch = COALESCE(excluded.screen_inch, screen_inch)""",
            (name.strip(), brand, cpu, ram_gb, storage_gb, screen_inch),
        )
        row = self.conn.execute("SELECT id FROM products WHERE name = ?", (name.strip(),)).fetchone()
        return int(row["id"])

    def upsert_source(self, name: str, kind: str = "website", base_url: str | None = None) -> int:
        self.conn.execute(
            """INSERT INTO sources (name, kind, base_url) VALUES (?, ?, ?)
               ON CONFLICT(name) DO UPDATE SET kind = excluded.kind,
                   base_url = COALESCE(excluded.base_url, base_url)""",
            (name.strip(), kind, base_url),
        )
        row = self.conn.execute("SELECT id FROM sources WHERE name = ?", (name.strip(),)).fetchone()
        return int(row["id"])

    def upsert_listing(self, product_id: int, source_id: int, url: str | None = None) -> int:
        self.conn.execute(
            """INSERT INTO listings (product_id, source_id, url) VALUES (?, ?, ?)
               ON CONFLICT(product_id, source_id) DO UPDATE SET url = COALESCE(excluded.url, url)""",
            (product_id, source_id, url),
        )
        row = self.conn.execute(
            "SELECT id FROM listings WHERE product_id = ? AND source_id = ?", (product_id, source_id)
        ).fetchone()
        return int(row["id"])

    def add_price(self, listing_id: int, price: float, in_stock: bool = True,
                  collected_at: datetime | str | None = None) -> bool:
        """Ghi một mức giá. Bỏ qua nếu đã có bản ghi cùng thời điểm. Trả về True nếu ghi mới."""
        if price is None or price <= 0:
            raise ValueError(f"Giá không hợp lệ: {price!r}")
        if collected_at is None:
            collected_at = datetime.now()
        if isinstance(collected_at, datetime):
            collected_at = collected_at.isoformat(timespec="seconds")
        cur = self.conn.execute(
            """INSERT OR IGNORE INTO price_history (listing_id, price, in_stock, collected_at)
               VALUES (?, ?, ?, ?)""",
            (listing_id, float(price), int(bool(in_stock)), collected_at),
        )
        return cur.rowcount > 0

    def commit(self) -> None:
        self.conn.commit()

    # ------------------------------------------------------------------ đọc
    def query_df(self, sql: str, params: tuple = ()) -> pd.DataFrame:
        return pd.read_sql_query(sql, self.conn, params=params)

    def products(self) -> pd.DataFrame:
        return self.query_df("SELECT * FROM products ORDER BY brand, name")

    def sources(self) -> pd.DataFrame:
        return self.query_df("SELECT * FROM sources ORDER BY name")

    def history(self, product_id: int | None = None, source: str | None = None,
                since: str | None = None) -> pd.DataFrame:
        """Toàn bộ lịch sử giá (có thể lọc theo sản phẩm, nguồn, thời gian)."""
        where, params = [], []
        if product_id is not None:
            where.append("p.id = ?")
            params.append(product_id)
        if source:
            where.append("s.name = ?")
            params.append(source)
        if since:
            where.append("h.collected_at >= ?")
            params.append(since)
        sql = HISTORY_SQL + (" WHERE " + " AND ".join(where) if where else "")
        sql += " ORDER BY h.collected_at, s.name"
        df = self.query_df(sql, tuple(params))
        if not df.empty:
            df["collected_at"] = pd.to_datetime(df["collected_at"])
        return df

    def latest_prices(self) -> pd.DataFrame:
        """Giá mới nhất của mỗi sản phẩm tại mỗi nguồn."""
        sql = HISTORY_SQL + """
        WHERE h.id = (SELECT h2.id FROM price_history h2
                      WHERE h2.listing_id = h.listing_id
                      ORDER BY h2.collected_at DESC LIMIT 1)
        ORDER BY p.name, h.price"""
        df = self.query_df(sql)
        if not df.empty:
            df["collected_at"] = pd.to_datetime(df["collected_at"])
        return df

    def counts(self) -> dict[str, int]:
        q = lambda t: self.conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]  # noqa: E731
        return {t: q(t) for t in ("products", "sources", "listings", "price_history")}

    def get_product_id(self, name: str) -> int | None:
        row = self.conn.execute("SELECT id FROM products WHERE name = ?", (name,)).fetchone()
        return int(row["id"]) if row else None
