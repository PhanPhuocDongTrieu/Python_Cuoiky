"""Sinh LỊCH SỬ GIÁ MÔ PHỎNG (lùi về quá khứ) cho các sản phẩm đã thu thập thật.

Mục đích: khi mới bắt đầu thu thập, mỗi sản phẩm chỉ có 1 điểm giá nên chưa vẽ được biểu đồ
biến động. Script này tạo thêm N ngày dữ liệu giả lập để DEMO các biểu đồ/chức năng phát hiện giá.

- Mọi bản ghi sinh ra có origin = 'simulated' -> giao diện có nút ẩn/xóa dữ liệu mô phỏng.
- Giá hiện tại (thu thập thật) được giữ nguyên làm điểm cuối của chuỗi.

    python main.py simulate --days 45
"""
from datetime import datetime, timedelta

import numpy as np

from . import db


def simulate_history(days: int = 45, seed: int = 42) -> tuple[int, int]:
    """Sinh `days` ngày giá mô phỏng lùi về trước điểm giá thật đầu tiên. Trả về (số điểm, số sản phẩm)."""
    rng = np.random.default_rng(seed)

    db.init_db()
    latest = db.load_latest()
    first_real = db.query_df(
        "SELECT product_id, MIN(collected_at) AS first_at FROM price_history "
        "WHERE origin != 'simulated' GROUP BY product_id"
    ).set_index("product_id")["first_at"]

    rows = []
    for p in latest.itertuples():
        if p.id not in first_real.index:
            continue
        start = datetime.strptime(first_real[p.id], "%Y-%m-%d %H:%M:%S")
        price = float(p.price)
        orig = float(p.original_price or p.price)
        # Đi ngược thời gian: mỗi ngày có xác suất nhỏ đổi giá (khuyến mãi / tăng giá)
        for d in range(1, days + 1):
            r = rng.random()
            if r < 0.05:
                price *= rng.uniform(1.03, 1.12)    # (ngược thời gian) trước đó đắt hơn -> hôm nay đang giảm
            elif r < 0.10:
                price *= rng.uniform(0.90, 0.97)
            price = min(price, orig * 1.05)
            rounded = int(round(price / 10_000) * 10_000)
            discount = round((orig - rounded) / orig * 100, 2) if orig > rounded else None
            ts = (start - timedelta(days=d)).replace(hour=9, minute=0, second=0)
            rows.append((p.id, rounded, int(orig), discount, ts.strftime("%Y-%m-%d %H:%M:%S"), "simulated"))

    with db.get_conn() as conn:
        conn.execute("DELETE FROM price_history WHERE origin = 'simulated'")
        conn.executemany(
            "INSERT INTO price_history (product_id, price, original_price, discount_pct, collected_at, origin) "
            "VALUES (?, ?, ?, ?, ?, ?)", rows,
        )
    return len(rows), len(first_real)
