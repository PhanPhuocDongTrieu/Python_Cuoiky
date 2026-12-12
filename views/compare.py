"""So sánh giá: cùng model ở nhiều nơi bán + mặt bằng giá giữa các nơi bán."""
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from src import analysis
from views.common import get_data, header_meta
from views.ui import data_table, SOURCE_COLORS, open_product, page_header, section, show_chart

latest, history, overview = get_data()
page_header("So sánh giá giữa các nơi bán", "Cùng một model, nơi nào đang bán rẻ hơn?", header_meta(history))
if overview.empty:
    st.info("Chưa có dữ liệu.")
    st.stop()

matches = analysis.cross_source_matches(latest)
summary = analysis.source_summary(latest)

k = st.columns(4)
k[0].metric("Model bán ở ≥ 2 nơi", len(matches), border=True, height="stretch")
k[1].metric("Chênh lệch trung bình", f"{matches['chenh_lech_pct'].mean():.1f}%" if not matches.empty else "—",
            border=True, height="stretch")
k[2].metric("Chênh lệch lớn nhất", f"{matches['chenh_lech_pct'].max():.1f}%" if not matches.empty else "—",
            border=True, height="stretch")
top = matches["re_nhat_tai"].value_counts() if not matches.empty else None
k[3].metric("Thường rẻ nhất", top.index[0] if top is not None else "—",
            f"{top.iloc[0]}/{len(matches)} model" if top is not None else None, delta_color="off", border=True, height="stretch")

# ------------------------------------------------------------------ cùng model
with st.container(border=True):
    section("Cùng model, khác nơi bán", "ghép theo mã model trong tên sản phẩm")
    if matches.empty:
        st.caption("Chưa có model nào xuất hiện ở từ 2 nơi bán. Thu thập thêm nguồn ở Quản trị → Thu thập.")
    else:
        srcs = [c for c in matches.columns if c in SOURCE_COLORS]
        table = matches
        cfg = {s: st.column_config.NumberColumn(s, format="localized", width=115) for s in srcs}
        cfg.update({"model_code": st.column_config.TextColumn("Mã model", width=175),
                    "name": st.column_config.TextColumn("Sản phẩm", width=300),
                    "chenh_lech": st.column_config.NumberColumn("Chênh lệch (₫)", format="localized"),
                    "chenh_lech_pct": st.column_config.ProgressColumn(
                        "Chênh lệch", format="%.1f%%", min_value=0, width=130,
                        max_value=float(max(matches["chenh_lech_pct"].max(), 1))),
                    "re_nhat_tai": st.column_config.TextColumn("Rẻ nhất tại", width=130)})
        event = data_table(table[["model_code", "name", *srcs, "chenh_lech_pct", "re_nhat_tai"]],
                             column_config=cfg, hide_index=True, on_select="rerun",
                             selection_mode="single-row", key="match_table")
        if event.selection.rows:
            code = matches.iloc[event.selection.rows[0]]["model_code"]
            items = latest[latest["model_code"] == code].sort_values("price")
            h = history[history["product_id"].isin(items["id"])]
            fig = go.Figure()
            for src, g in h.groupby("source_name"):
                fig.add_trace(go.Scatter(x=g["collected_at"], y=g["price"], name=src, mode="lines",
                                         line_shape="hv", line=dict(color=SOURCE_COLORS.get(src), width=2),
                                         hovertemplate="%{y:,.0f}₫<extra>" + src + "</extra>"))
            fig.update_layout(hovermode="x unified", yaxis_tickformat=",.0f")
            fig.update_xaxes(tickformat="%d/%m")
            show_chart(fig, 280)
            cols = st.columns(len(items))
            for col, it in zip(cols, items.itertuples()):
                if col.button(f"Xem tại {it.source_name}", key=f"cmp_{it.id}", width="stretch"):
                    open_product(it.id)
        else:
            st.caption("Chọn một dòng để xem lịch sử giá song song.")

# ------------------------------------------------------------------ mặt bằng giá
c1, c2 = st.columns([1.4, 1])
brands = latest["brand"].value_counts()
brands = brands[brands >= 5].index
with c1.container(border=True):
    section("Mặt bằng giá theo hãng", "triệu ₫")
    d = latest[latest["brand"].isin(brands)].assign(gia=lambda x: x["price"] / 1e6)
    fig = px.box(d, x="brand", y="gia", color="source_name", color_discrete_map=SOURCE_COLORS,
                 hover_name="name", labels={"brand": "", "gia": "", "source_name": ""})
    fig.update_traces(hovertemplate="%{y:.1f} triệu<extra></extra>")
    fig.update_layout(boxgap=0.3)
    show_chart(fig, 330)
with c2.container(border=True):
    section("Tổng quan nơi bán")
    data_table(summary, hide_index=True, column_config={
        "source_name": "Nơi bán", "so_san_pham": "Số mẫu",
        "gia_tb": None,
        "gia_trung_vi": st.column_config.NumberColumn("Trung vị (₫)", format="localized"),
        "gia_thap_nhat": st.column_config.NumberColumn("Thấp nhất (₫)", format="localized"),
        "gia_cao_nhat": None,
        "giam_gia_tb_pct": st.column_config.NumberColumn("Giảm TB", format="%.1f%%")})
    st.caption("Mỗi nơi bán một tập mẫu khác nhau nên so trung vị chỉ mang tính tham khảo; "
               "so sánh chính xác nằm ở bảng cùng model phía trên.")
