"""Pipeline: Thu thập -> Làm sạch -> Lưu CSDL. Dùng chung cho giao diện Streamlit và script CLI."""
from __future__ import annotations

import time
from typing import Callable

from . import config, db
from .collectors import COLLECTORS, make_session
from .processing import clean_items


def save_items(df, collected_at: str) -> int:
    """Lưu DataFrame sạch vào bảng products + price_history. Trả về số điểm giá mới."""
    saved = 0
    with db.get_conn() as conn:
        for row in df.to_dict("records"):
            data = {k: (None if _isna(row.get(k)) else row.get(k)) for k in db.PRODUCT_FIELDS}
            pid = db.upsert_product(conn, row["source"], row["external_id"], data, collected_at)
            if db.insert_price(conn, pid, int(row["price"]), int(row["original_price"]), collected_at):
                saved += 1
    return saved


def _isna(v) -> bool:
    try:
        return v != v  # NaN != NaN
    except Exception:
        return False


def run_collection(keywords: list[tuple[str, int]] | None = None,
                   sources: list[str] | None = None,
                   progress: Callable[[float, str], None] | None = None) -> dict:
    """Chạy thu thập cho mọi cặp (nguồn, từ khóa). keywords: [(keyword, max_items)]."""
    db.init_db()
    if keywords is None:
        kw = db.get_keywords(active_only=True)
        keywords = list(zip(kw["keyword"], kw["max_items"]))
    sources = sources or list(COLLECTORS)
    session = make_session()
    tasks = [(s, k, n) for s in sources for k, n in keywords]
    summary = {"found": 0, "saved": 0, "errors": []}
    collected_at = db.now_str()   # cùng 1 mốc thời gian cho cả lượt thu thập

    failed_sources: set[str] = set()
    for i, (src, keyword, max_items) in enumerate(tasks, start=1):
        started = db.now_str()
        if progress:
            progress((i - 1) / max(len(tasks), 1), f"[{src}] {keyword}")
        if src in failed_sources:
            # Nguồn vừa lỗi (bị chặn / quá tải) -> bỏ qua các từ khóa còn lại, tránh chờ lâu
            db.log_crawl(started, src, keyword, 0, 0, "skipped", "Bỏ qua do nguồn bị lỗi ở từ khóa trước")
            continue
        try:
            collector = COLLECTORS[src](session)
            raw = collector.search(keyword, int(max_items))
            clean = clean_items(raw)
            saved = save_items(clean, collected_at)
            summary["found"] += len(clean)
            summary["saved"] += saved
            db.log_crawl(started, src, keyword, len(clean), saved, "ok",
                         f"{len(raw)} kết quả thô, {len(clean)} laptop hợp lệ")
        except Exception as exc:  # ghi log rồi chạy tiếp các từ khóa khác
            failed_sources.add(src)
            summary["errors"].append(f"{src}/{keyword}: {exc}")
            db.log_crawl(started, src, keyword, 0, 0, "error", str(exc)[:500])
            continue
        time.sleep(getattr(collector, "DELAY", config.REQUEST_DELAY))

    if progress:
        progress(1.0, "Hoàn tất")
    return summary
