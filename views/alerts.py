"""Theo dõi giá: danh sách cảnh báo giá mục tiêu (CRUD) và giá bất thường."""
import plotly.express as px
import streamlit as st

from src import db
from src.analysis import BAD_SIGNALS, GOOD_SIGNALS
from views.common import PRODUCT_COLUMNS, get_data, header_meta, product_picker, refresh
from views.ui import ZOOM_HINT, data_table, open_product, page_header, product_card_html, section, show_chart, vnd

latest, history, overview = get_data()
page_header("Theo dõi giá", "Đặt mức giá mong muốn và theo dõi các mức giá bất thường", header_meta(history))
if overview.empty:
    st.info("Chưa có dữ liệu.")
    st.stop()

alerts = db.load_alerts()
tab_watch, tab_odd = st.tabs(["Danh sách theo dõi", "Giá bất thường"])

with tab_watch:
    hit = alerts[alerts["current_price"] <= alerts["target_price"]] if not alerts.empty else alerts
    if not hit.empty:
        section("Đã đạt giá mong muốn")
        cols = st.columns(4)
        for col, a in zip(cols, hit.head(4).itertuples()):
            p = overview[overview["id"] == a.product_id].iloc[0]
            with col.container(border=True):
                st.html(product_card_html(p))
                st.caption(f"Mục tiêu {vnd(a.target_price)}")
                if st.button("Xem", key=f"hit_{a.id}", width="stretch"):
                    open_product(a.product_id)

    head, add = st.columns([3, 1], vertical_alignment="bottom")
    with head:
        section("Đang theo dõi", f"{len(alerts)} sản phẩm")
    with add.popover("Thêm theo dõi", icon=":material/add:", width="stretch"):
        with st.form("add_alert", clear_on_submit=True, border=False):
            pid = product_picker(latest, "Sản phẩm", key="alert_pick")
            target = st.number_input("Báo khi giá ≤ (₫)", min_value=1_000_000, value=15_000_000, step=500_000)
            note = st.text_input("Ghi chú")
            if st.form_submit_button("Lưu", type="primary") and pid is not None:
                db.add_alert(pid, int(target), note or None)
                refresh()
                st.rerun()

    if alerts.empty:
        st.caption("Chưa theo dõi sản phẩm nào. Mở một sản phẩm và bấm “Báo khi giá giảm”, hoặc dùng nút Thêm theo dõi.")
    else:
        view = alerts.assign(
            status=(alerts["current_price"] <= alerts["target_price"]).map({True: "Đã đạt", False: "Đang chờ"}),
            gap=(alerts["current_price"] - alerts["target_price"]).clip(lower=0),
            progress=(alerts["target_price"] / alerts["current_price"]).clip(upper=1),
        )
        data_table(view[["name", "source_name", "current_price", "target_price", "gap", "progress", "status", "note"]],
                     hide_index=True, column_config={
                         "name": st.column_config.TextColumn("Sản phẩm", width="large"), "source_name": "Nơi bán",
                         "current_price": st.column_config.NumberColumn("Giá hiện tại (₫)", format="localized"),
                         "target_price": st.column_config.NumberColumn("Mục tiêu (₫)", format="localized"),
                         "gap": st.column_config.NumberColumn("Còn cách (₫)", format="localized"),
                         "progress": st.column_config.ProgressColumn("Mức tiến gần", min_value=0, max_value=1,
                                                                     format="percent"),
                         "status": "Trạng thái", "note": "Ghi chú"})

        with st.expander("Sửa hoặc xóa"):
            labels = {r.id: f"{r.name[:80]} · mục tiêu {vnd(r.target_price)}" for r in alerts.itertuples()}
            aid = st.selectbox("Mục theo dõi", list(labels), format_func=labels.get)
            row = alerts[alerts["id"] == aid].iloc[0]
            with st.form("edit_alert", border=False):
                c1, c2 = st.columns(2)
                new_target = c1.number_input("Mục tiêu (₫)", min_value=1_000_000, value=int(row["target_price"]),
                                             step=500_000)
                new_note = c2.text_input("Ghi chú", value=row["note"] or "")
                b1, b2, _ = st.columns([1, 1, 4])
                if b1.form_submit_button("Lưu", type="primary"):
                    db.update_alert(int(aid), int(new_target), new_note or None)
                    refresh()
                    st.rerun()
                if b2.form_submit_button("Xóa"):
                    db.delete_alert(int(aid))
                    refresh()
                    st.rerun()

with tab_odd:
    c1, c2 = st.columns(2)
    with c1.container(border=True):
        section("So với lịch sử của chính sản phẩm")
        st.caption("Thấp/cao nhất từng ghi nhận, giảm ≥ 5% so với lần trước, hoặc lệch ≥ 2 độ lệch chuẩn so với trung bình.")
        odd_h = overview[overview["history_signal"].isin(GOOD_SIGNALS | BAD_SIGNALS)]
        counts = odd_h["history_signal"].value_counts()
        if counts.empty:
            st.caption("Chưa đủ lịch sử giá để phát hiện bất thường (cần từ 2 lần ghi nhận).")
        else:
            st.html("".join(
                f'<span class="tag {"good" if s in GOOD_SIGNALS else "bad"}" style="margin-right:.35rem">{s}: {n}</span>'
                for s, n in counts.items()))
        data_table(odd_h.sort_values("change_pct")[["name", "source_name", "price", "change_pct", "history_signal"]],
                     column_config=PRODUCT_COLUMNS, hide_index=True, height=360)
    with c2.container(border=True):
        section("So với laptop cùng phân khúc", "CPU + RAM, ≥ 5 mẫu")
        st.caption("Giá nằm ngoài khoảng [Q1 − 1.5·IQR, Q3 + 1.5·IQR] của phân khúc.")
        seg = overview[overview["segment_size"] >= 5].assign(gia=lambda d: d["price"] / 1e6)
        seg["kind"] = seg["market_signal"].where(seg["market_signal"].isin(GOOD_SIGNALS | BAD_SIGNALS), "Trong khoảng")
        fig = px.strip(seg, x="gia", y="segment", color="kind", hover_name="name",
                       color_discrete_map={"Trong khoảng": "#c3c9d2", "Rẻ hơn phân khúc": "#0a7d32",
                                           "Đắt hơn phân khúc": "#c8331a"},
                       labels={"gia": "triệu ₫", "segment": "", "kind": ""})
        fig.update_traces(marker=dict(size=8, line=dict(width=1, color="white")),
                          hovertemplate="%{x:.1f} triệu<extra></extra>")
        fig.update_yaxes(fixedrange=True)
        fig.update_xaxes(minallowed=0)
        show_chart(fig, max(300, 30 * seg["segment"].nunique()))
        st.caption(ZOOM_HINT)

    odd_m = overview[overview["market_signal"].isin(GOOD_SIGNALS | BAD_SIGNALS)].sort_values("vs_segment_pct")
    with st.container(border=True):
        section("Chi tiết giá lệch phân khúc")
        data_table(odd_m[["name", "source_name", "segment", "price", "vs_segment_pct", "market_signal", "url"]],
                     column_config=PRODUCT_COLUMNS, hide_index=True)
