"""Dashboard theo dõi giá laptop (Streamlit).

Chạy:  streamlit run app.py
"""
from __future__ import annotations

import tempfile
from pathlib import Path

import pandas as pd
import streamlit as st

from laptop_tracker import analysis, charts, collector_service, compare, config
from laptop_tracker.database import Database
from laptop_tracker.search import SearchQuery, product_overview, search

st.set_page_config(page_title="Theo dõi giá Laptop", page_icon="💻", layout="wide")

vnd = charts.vnd
PRICE_COLS = ["best_price", "max_price", "current_price", "min_price", "avg_price", "price",
              "current", "min", "max", "mean", "first", "saving_vs_mean", "diff_vs_best"]


@st.cache_resource
def get_db() -> Database:
    config.ensure_dirs()
    return Database()


def fmt(df: pd.DataFrame) -> pd.DataFrame:
    """Định dạng cột tiền VND để hiển thị."""
    out = df.copy()
    for c in PRICE_COLS:
        if c in out.columns:
            out[c] = out[c].map(lambda v: vnd(v) if pd.notna(v) else "")
    for c in ("collected_at", "last_update"):
        if c in out.columns:
            out[c] = pd.to_datetime(out[c]).dt.strftime("%d/%m/%Y %H:%M")
    return out


db = get_db()

# ------------------------------------------------------------------ sidebar
st.sidebar.title("💻 Theo dõi giá Laptop")
page = st.sidebar.radio("Chức năng", ["📊 Tổng quan", "🔎 Tìm kiếm", "📈 Chi tiết & so sánh",
                                      "🚨 Cảnh báo giá", "⬇️ Thu thập dữ liệu"])
counts = db.counts()
st.sidebar.caption(f"{counts['products']} sản phẩm · {counts['sources']} nguồn · "
                   f"{counts['price_history']:,} bản ghi giá")

if counts["price_history"] == 0 and page != "⬇️ Thu thập dữ liệu":
    st.info("CSDL chưa có dữ liệu. Vào mục **⬇️ Thu thập dữ liệu** để nạp dữ liệu mẫu, "
            "nhập CSV hoặc thu thập từ website.")
    st.stop()


# ------------------------------------------------------------------ chi tiết sản phẩm
def product_detail(pid: int) -> None:
    hist_all = db.history(product_id=pid)
    info = hist_all.iloc[-1]
    st.subheader(info["product"])
    specs = [info["brand"], info["cpu"],
             f"{int(info['ram_gb'])}GB RAM" if pd.notna(info["ram_gb"]) else None,
             f"{int(info['storage_gb'])}GB SSD" if pd.notna(info["storage_gb"]) else None,
             f"{info['screen_inch']} inch" if pd.notna(info["screen_inch"]) else None]
    st.caption(" · ".join(str(s) for s in specs if s))

    cmp = compare.compare_sources(db, pid)
    best = cmp[cmp["is_best"]].iloc[0] if cmp["is_best"].any() else cmp.iloc[0]
    stats = analysis.product_stats(db, pid)
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Giá tốt nhất hiện tại", vnd(best["current_price"]), best["source"], delta_color="off")
    c2.metric("Thấp nhất từng ghi nhận", vnd(stats["min"].min()))
    c3.metric("Cao nhất từng ghi nhận", vnd(stats["max"].max()))
    spread = cmp["current_price"].max() - cmp["current_price"].min()
    c4.metric("Chênh lệch giữa các nguồn", vnd(spread))

    col_a, col_b, col_c = st.columns([2, 1, 1])
    rng = col_a.select_slider("Khoảng thời gian", ["30 ngày", "60 ngày", "90 ngày", "Tất cả"], value="Tất cả",
                              key=f"rng{pid}")
    show_ma = col_b.checkbox(f"Trung bình {config.MOVING_AVG_WINDOW} ngày", key=f"ma{pid}")
    show_an = col_c.checkbox("Đánh dấu giá cao/thấp", value=True, key=f"an{pid}")
    hist = hist_all
    if rng != "Tất cả":
        hist = hist_all[hist_all["collected_at"] >= hist_all["collected_at"].max()
                        - pd.Timedelta(days=int(rng.split()[0]))]
    st.plotly_chart(charts.price_history_figure(hist, "Biến động giá theo thời gian", show_ma=show_ma,
                                                show_anomalies=show_an), width="stretch")

    left, right = st.columns([3, 2])
    with left:
        st.markdown("**So sánh giữa các nguồn** (min/max/TB trong 30 ngày)")
        view = cmp[["source", "current_price", "diff_vs_best", "diff_pct", "in_stock",
                    "min_price", "max_price", "avg_price", "last_update", "url"]].copy()
        view["source"] = [("⭐ " if b else "") + s for s, b in zip(cmp["source"], cmp["is_best"])]
        st.dataframe(fmt(view), hide_index=True, width="stretch",
                     column_config={"url": st.column_config.LinkColumn("Link"),
                                    "diff_pct": st.column_config.NumberColumn("Chênh %", format="%.2f%%"),
                                    "in_stock": "Còn hàng"})
    with right:
        st.plotly_chart(charts.compare_bar_figure(cmp, "Giá hiện tại (thanh lỗi = min–max 30 ngày)"),
                        width="stretch")

    st.markdown("**Thống kê theo nguồn**")
    st.dataframe(fmt(stats[["source", "current", "min", "max", "mean", "change_pct",
                            "volatility_pct", "level", "n_points"]]),
                 hide_index=True, width="stretch",
                 column_config={"change_pct": st.column_config.NumberColumn("Thay đổi %", format="%.2f%%"),
                                "volatility_pct": st.column_config.NumberColumn("Biến động %", format="%.2f%%")})
    al = analysis.current_alerts(db, pid)
    for _, a in al.iterrows():
        (st.success if a["kind"] == analysis.LOW else st.error)(
            f"**{a['kind']}** tại {a['source']}: {vnd(a['price'])} — {a['reason']}")
    st.download_button("Tải lịch sử giá (CSV)", hist_all.to_csv(index=False).encode("utf-8-sig"),
                       file_name=f"lich_su_gia_{pid}.csv", mime="text/csv")


# ------------------------------------------------------------------ trang
if page == "📊 Tổng quan":
    st.title("📊 Tổng quan thị trường laptop")
    s = analysis.market_summary(db)
    c = st.columns(5)
    c[0].metric("Sản phẩm", s["products"])
    c[1].metric("Nguồn", s["sources"])
    c[2].metric("Giá TB (giá tốt nhất)", vnd(s["avg_price"]))
    c[3].metric("🟢 Đang giá thấp", s["low_alerts"])
    c[4].metric("🔴 Đang giá cao", s["high_alerts"])
    st.caption(f"Cập nhật lần cuối: {pd.to_datetime(s['last_update']):%d/%m/%Y %H:%M}")

    hist = db.history()
    left, right = st.columns(2)
    left.plotly_chart(charts.market_trend_figure(hist), width="stretch")
    overview = product_overview(db)
    right.plotly_chart(charts.brand_price_figure(overview), width="stretch")

    left, right = st.columns([3, 2])
    with left:
        st.markdown("**🔥 Đang gần mức giá thấp nhất lịch sử**")
        deals = analysis.best_deals(db, top=8)
        st.dataframe(fmt(deals[["product", "source", "current", "min", "mean", "saving_vs_mean", "position_pct"]]),
                     hide_index=True, width="stretch",
                     column_config={"position_pct": st.column_config.ProgressColumn(
                         "Vị trí trong khoảng min–max", format="%.0f%%", min_value=0, max_value=100)})
    with right:
        st.markdown("**🏆 Nguồn bán rẻ nhất**")
        rank = compare.cheapest_source_ranking(db)
        st.dataframe(rank.rename(columns={"source": "Nguồn", "products": "Số SP",
                                          "cheapest_count": "Số SP rẻ nhất",
                                          "avg_diff_pct": "Đắt hơn mức rẻ nhất TB (%)"}),
                     hide_index=True, width="stretch")

    st.markdown("**Bảng giá hiện tại giữa các nguồn**")
    st.dataframe(compare.price_matrix(db).style.format(lambda v: vnd(v) if isinstance(v, (int, float)) and pd.notna(v)
                                                       else ("—" if pd.isna(v) else v))
                 .highlight_min(axis=1, color="#bbf7d0", subset=pd.IndexSlice[:, list(db.sources()["name"])]),
                 width="stretch")

elif page == "🔎 Tìm kiếm":
    st.title("🔎 Tìm kiếm sản phẩm")
    overview = product_overview(db)
    c1, c2, c3 = st.columns([3, 1, 1])
    kw = c1.text_input("Từ khoá (tên, hãng, CPU)", placeholder="vd: dell i5, macbook, gaming…")
    brand = c2.selectbox("Hãng", ["Tất cả"] + sorted(overview["brand"].dropna().unique()))
    src = c3.selectbox("Nguồn", ["Tất cả"] + list(db.sources()["name"]))
    lo, hi = int(overview["best_price"].min()), int(overview["best_price"].max())
    c1, c2, c3, c4 = st.columns([3, 1, 1, 1])
    pr = c1.slider("Khoảng giá (triệu ₫)", lo // 1_000_000, hi // 1_000_000 + 1,
                   (lo // 1_000_000, hi // 1_000_000 + 1))
    ram = c2.selectbox("RAM tối thiểu", [0, 8, 16, 32], format_func=lambda r: "Bất kỳ" if r == 0 else f"{r}GB")
    sort = c3.selectbox("Sắp xếp", ["best_price", "saving", "name"],
                        format_func={"best_price": "Giá tăng dần", "saving": "Chênh lệch nguồn lớn",
                                     "name": "Tên A–Z"}.get)
    stock = c4.checkbox("Chỉ còn hàng")
    q = SearchQuery(keyword=kw, brand=None if brand == "Tất cả" else brand,
                    min_price=pr[0] * 1_000_000, max_price=pr[1] * 1_000_000, min_ram=ram or None,
                    source=None if src == "Tất cả" else src, in_stock_only=stock, sort_by=sort)
    res = search(db, q)
    st.caption(f"Tìm thấy {len(res)} sản phẩm")
    st.dataframe(fmt(res[["product", "brand", "cpu", "ram_gb", "storage_gb", "best_price", "best_source",
                          "max_price", "spread_pct", "n_sources", "in_stock"]]),
                 hide_index=True, width="stretch",
                 column_config={"spread_pct": st.column_config.NumberColumn("Chênh lệch %", format="%.2f%%")})
    if not res.empty:
        name = st.selectbox("Xem chi tiết sản phẩm", res["product"])
        st.divider()
        product_detail(int(res[res["product"] == name].iloc[0]["product_id"]))

elif page == "📈 Chi tiết & so sánh":
    st.title("📈 Biến động giá & so sánh nguồn")
    prods = db.products()
    name = st.selectbox("Chọn sản phẩm", prods["name"])
    product_detail(int(prods[prods["name"] == name].iloc[0]["id"]))

elif page == "🚨 Cảnh báo giá":
    st.title("🚨 Phát hiện giá cao / thấp")
    st.caption(f"Quy tắc: giá lệch ≥ {config.DROP_ALERT_PCT:.0f}% so với mức thường (trung vị {config.MOVING_AVG_WINDOW * 2} ngày "
               f"trước đó, |z-score| ≥ {config.ZSCORE_THRESHOLD}, hoặc vượt đỉnh / thủng đáy lịch sử.")
    al = analysis.current_alerts(db)
    left, right = st.columns(2)
    for col, kind, icon in ((left, analysis.LOW, "🟢"), (right, analysis.HIGH, "🔴")):
        with col:
            sub = al[al["kind"] == kind]
            st.subheader(f"{icon} {kind} hiện tại ({len(sub)})")
            if sub.empty:
                st.write("Không có.")
            else:
                st.dataframe(fmt(sub[["product", "source", "price", "pct_vs_base", "reason"]]),
                             hide_index=True, width="stretch",
                             column_config={"pct_vs_base": st.column_config.NumberColumn("So với mức thường", format="%+.1f%%")})
    st.subheader("Lịch sử các lần giá bất thường")
    days = st.slider("Trong bao nhiêu ngày gần nhất", 7, 365, 60)
    hist = db.history()
    an = analysis.detect_anomalies(hist)
    an = an[an["collected_at"] >= hist["collected_at"].max() - pd.Timedelta(days=days)]
    kinds = st.multiselect("Loại", [analysis.LOW, analysis.HIGH], [analysis.LOW, analysis.HIGH])
    an = an[an["kind"].isin(kinds)].sort_values("collected_at", ascending=False)
    st.dataframe(fmt(an[["collected_at", "product", "source", "kind", "price", "baseline", "pct_vs_base", "zscore"]]
                     .rename(columns={"baseline": "avg_price"})),
                 hide_index=True, width="stretch",
                 column_config={"pct_vs_base": st.column_config.NumberColumn("So với mức thường", format="%+.1f%%")})

elif page == "⬇️ Thu thập dữ liệu":
    st.title("⬇️ Thu thập dữ liệu giá")
    st.markdown("**1. Website** — các trang cấu hình trong `config/sources.json`")
    webs = collector_service.load_web_sources(only_enabled=False)
    st.write(", ".join(f"`{w.name}`" + ("" if w.enabled else " (tắt)") for w in webs) or "Chưa cấu hình website nào.")
    if st.button("Thu thập từ website ngay"):
        with st.spinner("Đang thu thập…"):
            for r in collector_service.collect_websites(db):
                st.success(str(r))

    st.markdown("**2. Dataset CSV** — cột bắt buộc: `product, source, price, collected_at`")
    up = st.file_uploader("Chọn file CSV", type="csv")
    if up is not None and st.button("Nhập file CSV"):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / up.name
            p.write_bytes(up.getvalue())
            try:
                st.success(str(collector_service.import_csv(db, p)))
            except ValueError as e:
                st.error(str(e))

    st.markdown("**3. Dữ liệu mẫu** — giả lập lịch sử giá nhiều ngày tại 3 cửa hàng giả định (để demo)")
    days = st.number_input("Số ngày", 30, 365, 120, step=30)
    if st.button("Nạp dữ liệu mẫu"):
        st.success(str(collector_service.seed_sample(db, days=int(days))))
    st.divider()
    st.json(db.counts())
