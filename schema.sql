-- =====================================================================
-- Schema CSDL: Hệ thống theo dõi & phân tích giá Laptop (SQLite)
-- =====================================================================
PRAGMA foreign_keys = ON;

-- Nguồn dữ liệu (website / API / nhập tay)
CREATE TABLE IF NOT EXISTS sources (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    code      TEXT    NOT NULL UNIQUE,          -- 'tiki', 'fptshop', 'manual'
    name      TEXT    NOT NULL,
    base_url  TEXT
);

-- Từ khóa được theo dõi (bộ thu thập sẽ tìm theo các từ khóa này)
CREATE TABLE IF NOT EXISTS keywords (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    keyword    TEXT    NOT NULL UNIQUE,
    max_items  INTEGER NOT NULL DEFAULT 40,
    active     INTEGER NOT NULL DEFAULT 1,
    created_at TEXT    NOT NULL DEFAULT (datetime('now', 'localtime'))
);

-- Sản phẩm (mỗi sản phẩm thuộc đúng 1 nguồn)
CREATE TABLE IF NOT EXISTS products (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    source_id    INTEGER NOT NULL REFERENCES sources(id),
    external_id  TEXT    NOT NULL,              -- mã sản phẩm phía nguồn
    name         TEXT    NOT NULL,
    brand        TEXT,
    model_code   TEXT,                          -- mã model trích từ tên, dùng để ghép giữa các nguồn
    cpu          TEXT,                          -- dòng CPU đã chuẩn hóa (VD: 'Intel Core i5')
    ram_gb       INTEGER,
    storage_gb   INTEGER,
    screen_inch  REAL,
    url          TEXT,
    image_url    TEXT,
    keyword      TEXT,                          -- từ khóa đã tìm ra sản phẩm này
    note         TEXT,
    is_tracked   INTEGER NOT NULL DEFAULT 1,
    first_seen   TEXT    NOT NULL,
    last_seen    TEXT    NOT NULL,
    UNIQUE (source_id, external_id)
);

-- Lịch sử giá: mỗi lần thu thập sinh ra 1 bản ghi
CREATE TABLE IF NOT EXISTS price_history (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    product_id     INTEGER NOT NULL REFERENCES products(id) ON DELETE CASCADE,
    price          INTEGER NOT NULL CHECK (price > 0),
    original_price INTEGER,
    discount_pct   REAL,
    collected_at   TEXT    NOT NULL,
    origin         TEXT    NOT NULL DEFAULT 'crawl'   -- 'crawl' | 'manual' | 'dataset' | 'simulated'
);

-- Cảnh báo giá do người dùng đặt
CREATE TABLE IF NOT EXISTS price_alerts (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    product_id   INTEGER NOT NULL REFERENCES products(id) ON DELETE CASCADE,
    target_price INTEGER NOT NULL CHECK (target_price > 0),
    note         TEXT,
    created_at   TEXT    NOT NULL DEFAULT (datetime('now', 'localtime'))
);

-- Nhật ký các lần thu thập
CREATE TABLE IF NOT EXISTS crawl_logs (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    started_at  TEXT NOT NULL,
    finished_at TEXT,
    source_code TEXT NOT NULL,
    keyword     TEXT NOT NULL,
    items_found INTEGER DEFAULT 0,
    items_saved INTEGER DEFAULT 0,
    status      TEXT NOT NULL,                  -- 'ok' | 'error'
    message     TEXT
);

CREATE INDEX IF NOT EXISTS idx_history_product_time ON price_history(product_id, collected_at);
CREATE INDEX IF NOT EXISTS idx_products_model ON products(model_code);
CREATE INDEX IF NOT EXISTS idx_products_brand ON products(brand);

-- View: giá mới nhất của từng sản phẩm
CREATE VIEW IF NOT EXISTS v_latest_price AS
SELECT p.*, s.code AS source_code, s.name AS source_name,
       h.price, h.original_price, h.discount_pct, h.collected_at
FROM products p
JOIN sources s ON s.id = p.source_id
JOIN price_history h ON h.id = (
    SELECT id FROM price_history
    WHERE product_id = p.id
    ORDER BY collected_at DESC, id DESC
    LIMIT 1
);

INSERT OR IGNORE INTO sources (code, name, base_url) VALUES
    ('tiki',    'Tiki',      'https://tiki.vn'),
    ('fptshop', 'FPT Shop',  'https://fptshop.com.vn'),
    ('tgdd',    'Thế Giới Di Động', 'https://www.thegioididong.com'),
    ('manual',  'Nhập tay',  NULL);
