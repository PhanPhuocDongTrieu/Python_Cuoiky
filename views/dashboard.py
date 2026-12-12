"""Tổng quan: KPI, chỉ số giá theo thời gian, top biến động, ưu đãi nổi bật, phân bố giá."""
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from src.analysis import LOWEST, daily_series, price_index
from views.common import get_data, header_meta
from views.ui import (ZOOM_HINT, candle_figure, index_candles, SOURCE_COLORS, esc, millions, page_header, product_grid, section, show_chart,
                      thumb, vnd)

latest, history, overview = get_data()
page_header("Tổng quan thị trường laptop", "Giá bán lẻ tổng hợp từ FPT Shop, Thế Giới Di Động và Tiki",
            header_meta(history))

if overview.empty:
    st.info("Chưa có dữ liệu. Vào **Quản trị → Thu thập** để lấy giá lần đầu.")
    st.stop()

df = overview

# ------------------------------------------------------------------ KPI
daily = daily_series(history, df["id"].tolist())
if not daily.empty:
    daily = daily.merge(df[["id", "source_name"]], left_on="product_id", right_on="id")
market = price_index(daily, start=daily["date"].max() - pd.Timedelta(days=30)) if not daily.empty else daily
spark = market["index"].round(2).tolist() if len(market) > 1 else None
delta_30 = market["index"].iloc[-1] - 100 if len(market) > 1 else None

new_7d = (pd.to_datetime(df["first_seen"]) >= pd.Timestamp.now() - pd.Timedelta(days=7)).sum()
dropping = int((df["change_pct"] < 0).sum())

k = st.columns(5)
k[0].metric("Sản phẩm theo dõi", f"{len(df):,}".replace(",", "."),
            f"+{new_7d} mẫu mới trong 7 ngày" if 0 < new_7d < len(df) else None, delta_color="off", border=True, height="stretch")
k[1].metric("Giá trung vị", millions(df["price"].median()),
            None if delta_30 is None else f"{delta_30:+.1f}% / 30 ngày",
            delta_color="inverse", border=True, height="stretch", chart_data=spark, chart_type="area",
            help="Chỉ số giá nối chuỗi: so sánh giá từng sản phẩm với chính nó qua từng ngày.")
k[2].metric("Giảm TB so với niêm yết", f"{df['discount_pct'].fillna(0).mean():.1f}%", border=True, height="stretch")
k[3].metric("Vừa giảm giá", dropping, f"{dropping / len(df) * 100:.0f}% sản phẩm", delta_color="off",
            border=True, height="stretch")
k[4].metric("Đang ở đáy giá", int((df["history_signal"] == LOWEST).sum()), border=True, height="stretch")

# ------------------------------------------------ chỉ số giá + top movers
left, right = st.columns([2.1, 1])
with left.container(border=True):
    head, kind_col, ctrl = st.columns([1.2, 0.7, 1], vertical_alignment="center")
    kind = kind_col.segmented_control("Kiểu", ["Đường", "Nến"], default="Đường",
                                      label_visibility="collapsed", key="dash_kind")
    with head:
        section("Chỉ số giá", "đầu kỳ = 100" if kind != "Nến" else "toàn thị trường · đầu kỳ = 100")
    rng = ctrl.segmented_control("Khoảng", ["30 ngày", "90 ngày", "Tất cả"], default="30 ngày",
                                 label_visibility="collapsed", key="dash_range")
    if daily.empty or daily["date"].nunique() < 2:
        st.caption("Cần dữ liệu ít nhất 2 ngày để vẽ xu hướng.")
    else:
        start = None if rng in (None, "Tất cả") else daily["date"].max() - pd.Timedelta(days=int(rng.split()[0]))
    if kind == "Nến" and not (daily.empty or daily["date"].nunique() < 2):
        days = (daily["date"].max() - (start or daily["date"].min())).days
        freq = "D" if days <= 31 else "2D" if days <= 60 else "W"
        show_chart(index_candles(price_index(daily, start=start), freq), 300)
        st.caption({"D": "Mỗi nến = 1 ngày", "2D": "Mỗi nến = 2 ngày", "W": "Mỗi nến = 1 tuần"}[freq]
                   + " · đỏ: giá tăng · xanh: giá giảm · " + ZOOM_HINT.lower())
    elif not (daily.empty or daily["date"].nunique() < 2):
        trend = price_index(daily, "source_name", start)
        fig = go.Figure()
        for src, g in trend.groupby("group"):
            fig.add_trace(go.Scatter(x=g["date"], y=g["index"], name=src, mode="lines",
                                     line=dict(color=SOURCE_COLORS.get(src), width=2),
                                     hovertemplate="%{y:.1f}<extra>" + src + "</extra>"))
        fig.add_hline(y=100, line_dash="dot", line_color="#9ca3af", line_width=1)
        fig.update_layout(hovermode="x unified", yaxis_title=None, xaxis_title=None)
        fig.update_xaxes(tickformat="%d/%m")
        show_chart(fig, 300)
        st.caption(ZOOM_HINT)

with right.container(border=True, height=375):
    section("Giảm mạnh nhất", "so với lần ghi nhận trước")
    movers = df[df["change_pct"] < 0].nsmallest(6, "change_pct")
    if movers.empty:
        st.caption("Chưa có biến động.")
    rows = []
    for p in movers.itertuples():
        rows.append(
            f'<a href="/product?id={p.id}" target="_self" style="display:flex;gap:.6rem;align-items:center;'
            f'padding:.4rem 0;border-bottom:1px solid #f0f1f4;text-decoration:none;color:inherit">'
            f'<img src="{esc(thumb(p.image_url, 120))}" style="width:38px;height:38px;object-fit:contain">'
            f'<div style="flex:1;min-width:0"><div style="font-size:.8rem;white-space:nowrap;overflow:hidden;'
            f'text-overflow:ellipsis">{esc(p.name)}</div><div class="muted" style="font-size:.72rem">'
            f'{esc(p.source_name)}</div></div><div style="text-align:right"><div class="num" '
            f'style="font-size:.82rem;font-weight:600">{vnd(p.price)}</div><div class="num" '
            f'style="font-size:.72rem;color:#0a7d32;font-weight:600">▼ {abs(p.change_pct):.1f}%</div></div></a>')
    if rows:
        st.html("".join(rows))

# ------------------------------------------------------------ ưu đãi
section("Ưu đãi đáng chú ý", "đang ở giá thấp nhất và giảm sâu so với niêm yết")
deals = df[df["history_signal"] == LOWEST].nlargest(4, "discount_pct")
if len(deals) < 4:
    deals = df.nlargest(4, "discount_pct")
product_grid(deals, cols=4, key="deal")

# ------------------------------------------------------------ phân bố
c1, c2 = st.columns(2)
with c1.container(border=True):
    section("Mặt bằng giá theo nơi bán", "triệu ₫")
    show_chart(candle_figure(df, "source_name"), 300)
    st.caption("Thân nến: 50% sản phẩm ở giữa · vạch trắng: trung vị · bóng: 90% sản phẩm · "
               "xanh/đỏ: rẻ/đắt hơn mặt bằng chung · cột dưới: số mẫu")
with c2.container(border=True):
    section("Giá trung vị theo hãng", "hãng có từ 2 mẫu")
    b = (df.groupby("brand").agg(gia=("price", "median"), n=("id", "count")).query("n >= 2")
         .sort_values("gia").reset_index())
    fig = go.Figure(go.Bar(x=b["gia"] / 1e6, y=b["brand"], orientation="h", marker_color="#257de0",
                           text=[f"<b>{g / 1e6:.1f} tr</b> · {n} mẫu".replace(".", ",") for g, n in zip(b["gia"], b["n"])],
                           textposition="outside", cliponaxis=False,
                           hovertemplate="%{y}: %{x:.1f} triệu<extra></extra>"))
    fig.update_traces(marker=dict(cornerradius=4), textfont=dict(size=11, color="#3b4350"))
    fig.update_layout(xaxis=dict(showticklabels=False, showgrid=False, linecolor="rgba(0,0,0,0)", ticks="",
                                 range=[0, b["gia"].max() / 1e6 * 1.3], minallowed=0),
                      yaxis=dict(fixedrange=True), bargap=0.35)
    show_chart(fig, 280)
