"""Trang Thu thập: chạy bộ thu thập ngay trên giao diện + xem nhật ký."""
import streamlit as st

from src import db
from src.collectors import COLLECTORS
from src.importers import load_web_sources, run_web_collection
from src.pipeline import run_collection
from views.common import refresh
from views.ui import data_table, page_header, section

page_header("Thu thập dữ liệu", "Lấy giá mới nhất từ các nơi bán theo danh sách từ khóa")

SOURCE_NAMES = {"fptshop": "FPT Shop (API JSON)", "tgdd": "Thế Giới Di Động (Web Scraping HTML)",
                "tiki": "Tiki (API JSON)"}

status = db.query_df(
    "SELECT source_code, MAX(finished_at) AS last_run, "
    "(SELECT status FROM crawl_logs c2 WHERE c2.source_code = c.source_code "
    " AND c2.status != 'skipped' ORDER BY id DESC LIMIT 1) AS last_status "
    "FROM crawl_logs c GROUP BY source_code").set_index("source_code")
cols = st.columns(len(COLLECTORS))
for col, code in zip(cols, COLLECTORS):
    with col.container(border=True):
        name = SOURCE_NAMES[code].split(" (")[0]
        method = SOURCE_NAMES[code].split(" (")[1].rstrip(")")
        if code in status.index:
            s = status.loc[code]
            ok = s["last_status"] == "ok"
            badge = '<span class="tag good">Hoạt động</span>' if ok else '<span class="tag bad">Lỗi / bị chặn</span>'
            info = f"Lần chạy cuối {s['last_run'][11:16]} {s['last_run'][8:10]}/{s['last_run'][5:7]}"
        else:
            badge, info = '<span class="tag neutral">Chưa chạy</span>', ""
        st.html(f'<div style="display:flex;justify-content:space-between;align-items:center">'
                f'<b>{name}</b>{badge}</div><div class="muted">{method}</div><div class="muted">{info}</div>')

kw = db.get_keywords(active_only=True)
with st.form("collect"):
    sources = st.multiselect("Nguồn", list(COLLECTORS), default=list(COLLECTORS),
                             format_func=SOURCE_NAMES.get)
    keywords = st.multiselect("Từ khóa (quản lý ở Quản trị → Dữ liệu)", kw["keyword"].tolist(),
                              default=kw["keyword"].tolist())
    max_items = st.slider("Số sản phẩm tối đa mỗi từ khóa / nguồn", 10, 100, 40, 10)
    go = st.form_submit_button("Thu thập ngay", type="primary")

if go:
    if not sources or not keywords:
        st.error("Chọn ít nhất 1 nguồn và 1 từ khóa.")
    else:
        bar = st.progress(0.0, text="Bắt đầu...")
        result = run_collection([(k, max_items) for k in keywords], sources,
                                progress=lambda p, msg: bar.progress(min(p, 1.0), text=msg))
        refresh()
        st.success(f"Hoàn tất: {result['found']} laptop hợp lệ, {result['saved']} điểm giá mới được lưu.")
        for err in result["errors"]:
            st.warning(err)

with st.expander("Website khác (cấu hình bằng CSS selector)"):
    sites = load_web_sources(only_enabled=False)
    st.markdown("Thêm website trong `config/sources.json` (khung sản phẩm, tên, giá… bằng CSS selector) "
                "rồi đặt `\"enabled\": true`. Bộ thu thập tôn trọng `robots.txt` và nghỉ giữa các trang.")
    if sites:
        st.html("".join(
            f'<div style="display:flex;gap:.5rem;align-items:center;margin:.2rem 0"><b>{s["name"]}</b>'
            f'<span class="tag {"good" if s.get("enabled", True) else "neutral"}">'
            f'{"Đang bật" if s.get("enabled", True) else "Tắt"}</span>'
            f'<span class="muted">{len(s.get("pages", []))} trang</span></div>' for s in sites))
    enabled = [s for s in sites if s.get("enabled", True)]
    if st.button("Thu thập các website đang bật", disabled=not enabled):
        with st.spinner("Đang thu thập..."):
            r = run_web_collection()
        refresh()
        st.success(f"{r['found']} laptop hợp lệ, {r['saved']} điểm giá mới.")
        for err in r["errors"]:
            st.warning(err)

section("Nhật ký thu thập")
logs = db.load_logs()
if logs.empty:
    st.caption("Chưa có lần thu thập nào.")
else:
    logs = logs.assign(
        source_code=logs["source_code"].map(lambda c: SOURCE_NAMES.get(c, c).split(" (")[0]),
        status=logs["status"].map({"ok": "Thành công", "error": "Lỗi", "skipped": "Bỏ qua"}).fillna(logs["status"]))
    data_table(logs.drop(columns="id"), hide_index=True, column_config={
        "started_at": st.column_config.TextColumn("Bắt đầu", width=150),
        "finished_at": None,
        "source_code": st.column_config.TextColumn("Nguồn", width=130),
        "keyword": st.column_config.TextColumn("Từ khóa", width=110),
        "items_found": st.column_config.NumberColumn("Laptop hợp lệ", width=100),
        "items_saved": st.column_config.NumberColumn("Điểm giá mới", width=100),
        "status": st.column_config.TextColumn("Trạng thái", width=95),
        "message": st.column_config.TextColumn("Thông tin", width="large")}, height=420)

with st.expander("Thu thập tự động theo lịch"):
    st.markdown("""
Để có **lịch sử giá theo thời gian**, chạy script thu thập định kỳ (VD: mỗi ngày 2 lần):

- Chạy lặp liên tục: `python main.py collect --every 360` (mỗi 6 giờ)
- **Windows Task Scheduler**: tạo task chạy
  `"<đường dẫn>\\.venv\\Scripts\\python.exe" main.py collect`, *Start in* = thư mục dự án.
- **Linux/macOS cron**: `0 8,20 * * * cd /path/du_an && .venv/bin/python main.py collect`
""")
