"""Chi tiết 1 sản phẩm (mở qua ?id=...): giá, lịch sử giá, so sánh nơi bán, sản phẩm cùng phân khúc."""
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from src import analysis, db
from views.common import get_data, product_picker, refresh
from views.ui import (ZOOM_HINT, data_table, SOURCE_COLORS, esc, page_header, product_grid, section, show_chart, signal_tag,
                      source_tag, tag, thumb, vnd)

latest, history, overview = get_data()
if overview.empty:
    st.info("Chưa có dữ liệu.")
    st.stop()

try:
    pid = int(st.query_params.get("id", ""))
except ValueError:
    pid = None
if pid not in set(overview["id"]):
    page_header("Chi tiết sản phẩm")
    pid = product_picker(overview, "Chọn sản phẩm", key="detail_pick")
    st.query_params["id"] = str(pid)

p = overview[overview["id"] == pid].iloc[0]
h = history[history["product_id"] == pid].sort_values("collected_at")

st.page_link("views/products.py", label="Sản phẩm", icon=":material/arrow_back:")

# ------------------------------------------------------------------ phần đầu
c_img, c_info, c_price = st.columns([1, 1.7, 1.15], gap="medium")
with c_img.container(border=True):
    st.html(f'<div style="height:230px;display:flex;align-items:center;justify-content:center">'
            f'<img src="{esc(thumb(p["image_url"], 500))}" style="max-height:220px;max-width:100%;'
            f'object-fit:contain"></div>')

with c_info:
    st.html(f'<div class="crumb">{esc(p["brand"])} · {esc(p["cpu"])}</div>'
            f'<h2 style="font-size:1.3rem;font-weight:700;margin:0 0 .3rem 0;line-height:1.7rem">{esc(p["name"])}</h2>')
    chips = [p["cpu"]]
    if pd.notna(p["ram_gb"]):
        chips.append(f"RAM {int(p['ram_gb'])} GB")
    if pd.notna(p["storage_gb"]):
        chips.append(f"SSD {int(p['storage_gb'])} GB" if p["storage_gb"] < 1024 else f"SSD {p['storage_gb'] / 1024:g} TB")
    if pd.notna(p["screen_inch"]):
        chips.append(f'{p["screen_inch"]:g}"')
    if pd.notna(p["model_code"]):
        chips.append(f"Mã {p['model_code']}")
    st.html('<div class="spec-chips">' + "".join(f"<span>{esc(c)}</span>" for c in chips) + "</div>")
    tags = [source_tag(p["source_name"]), signal_tag(p["history_signal"]), signal_tag(p["market_signal"])]
    st.html('<div style="display:flex;gap:.35rem;flex-wrap:wrap">' + "".join(t for t in tags if t) + "</div>")
    since = h["collected_at"].min() if not h.empty else pd.to_datetime(p["first_seen"])
    st.html(f'<div class="muted" style="margin-top:.8rem">Dữ liệu từ {since:%d/%m/%Y}'
            f' · {int(p["n_points"])} lần ghi nhận · cập nhật {pd.to_datetime(p["collected_at"]):%H:%M %d/%m/%Y}</div>')
    if pd.notna(p["note"]) and p["note"]:
        st.caption(f"Ghi chú: {p['note']}")

with c_price.container(border=True):
    old = ""
    if pd.notna(p["original_price"]) and p["original_price"] > p["price"]:
        sale = tag("-{:.0f}%".format(p["discount_pct"]), "sale")
        old = f'<span class="hero-old">{vnd(p["original_price"])}</span> {sale}'
    delta = ""
    if pd.notna(p["change_pct"]) and p["change_pct"] != 0:
        color = "#0a7d32" if p["change_pct"] < 0 else "#b42d16"
        arrow = "▼" if p["change_pct"] < 0 else "▲"
        delta = (f'<div class="num" style="color:{color};font-size:.85rem;font-weight:600">{arrow} '
                 f'{vnd(abs(p["change"]))} ({abs(p["change_pct"]):.1f}%) so với lần trước</div>')
    low_at = h.loc[h["price"].idxmin(), "collected_at"] if not h.empty else None
    st.html(f'<div class="muted">Giá hiện tại</div><div class="hero-price">{vnd(p["price"])}</div>'
            f'<div style="margin:.15rem 0 .35rem 0">{old}</div>{delta}'
            f'<div class="muted num" style="margin-top:.5rem">Thấp nhất {vnd(p["min_price"])}'
            f'{f" ({low_at:%d/%m})" if low_at is not None else ""} · Cao nhất {vnd(p["max_price"])}</div>')
    if pd.notna(p["url"]) and p["url"]:
        st.link_button(f"Đến {p['source_name']}", p["url"], type="primary", width="stretch",
                       icon=":material/open_in_new:")
    with st.popover("Báo khi giá giảm", icon=":material/notifications:", width="stretch"):
        with st.form("alert_form", border=False):
            target = st.number_input("Báo khi giá ≤ (₫)", min_value=1_000_000, step=500_000,
                                     value=int(p["price"] * 0.95 // 100_000 * 100_000))
            note = st.text_input("Ghi chú", placeholder="Không bắt buộc")
            if st.form_submit_button("Lưu", type="primary", width="stretch"):
                db.add_alert(int(pid), int(target), note or None)
                refresh()
                st.toast(f"Sẽ báo khi giá xuống {vnd(target)}", icon=":material/check:")

# ------------------------------------------------------------------ lịch sử giá
with st.container(border=True):
    head, ctrl = st.columns([1, 1], vertical_alignment="center")
    with head:
        section("Lịch sử giá")
    rng = ctrl.segmented_control("Khoảng", ["30 ngày", "90 ngày", "Tất cả"], default="Tất cả",
                                 label_visibility="collapsed", key="detail_range")
    hr = h
    if rng and rng != "Tất cả" and not h.empty:
        hr = h[h["collected_at"] >= h["collected_at"].max() - pd.Timedelta(days=int(rng.split()[0]))]
    if (hr["origin"] == "simulated").any():
        st.html(tag("Có dữ liệu mô phỏng trong khoảng này", "bad"))
    color = SOURCE_COLORS.get(p["source_name"], "#257de0")
    fig = go.Figure()
    if hr["original_price"].notna().any():
        fig.add_trace(go.Scatter(x=hr["collected_at"], y=hr["original_price"], name="Giá niêm yết",
                                 mode="lines", line_shape="hv", line=dict(color="#b8bec8", width=1.5, dash="dot"),
                                 hovertemplate="%{y:,.0f}₫<extra>Niêm yết</extra>"))
    fig.add_trace(go.Scatter(x=hr["collected_at"], y=hr["price"], name="Giá bán", mode="lines",
                             line_shape="hv", line=dict(color=color, width=2.2),
                             fill="tozeroy", fillcolor="rgba(37,125,224,0.06)",
                             hovertemplate="%{y:,.0f}₫<extra>Giá bán</extra>"))
    if not hr.empty:
        lo, hi = hr.loc[hr["price"].idxmin()], hr.loc[hr["price"].idxmax()]
        t0, t1 = hr["collected_at"].min(), hr["collected_at"].max()
        for pt, label, c in [(lo, "Thấp nhất", "#0a7d32"), (hi, "Cao nhất", "#b42d16")]:
            # nhãn ở sát mép thì lệch vào trong để không bị cắt
            frac = (pt["collected_at"] - t0) / (t1 - t0) if t1 > t0 else 0.5
            pos = "top right" if frac < 0.15 else "top left" if frac > 0.85 else "top center"
            fig.add_trace(go.Scatter(x=[pt["collected_at"]], y=[pt["price"]], mode="markers+text",
                                     marker=dict(size=9, color=c, line=dict(color="white", width=2)),
                                     text=[f"{label} {vnd(pt['price'])}"], textposition=pos,
                                     textfont=dict(size=11, color=c), showlegend=False, hoverinfo="skip"))
        # điểm lệch >= 10% so với "mức giá thường" (trung vị 14 lần ghi nhận trước đó)
        an = analysis.detect_anomalies(h)
        an = an[an["collected_at"].isin(hr["collected_at"])]
        for kind, c, sym in [(analysis.LOW_POINT, "#0a7d32", "triangle-down"),
                             (analysis.HIGH_POINT, "#b42d16", "triangle-up")]:
            a = an[an["kind"] == kind]
            if not a.empty:
                fig.add_trace(go.Scatter(x=a["collected_at"], y=a["price"], mode="markers", name=kind,
                                         marker=dict(size=10, color=c, symbol=sym, line=dict(color="white", width=1)),
                                         customdata=a["pct_vs_base"],
                                         hovertemplate="%{y:,.0f}₫ · %{customdata:+.1f}% so với mức thường"
                                                       "<extra>" + kind + "</extra>"))
        pad = (hr["price"].max() - hr["price"].min()) * 0.25 or hr["price"].max() * 0.05
        fig.update_yaxes(range=[hr["price"].min() - pad, max(hr["price"].max(), hr["original_price"].max()) + pad])
    fig.update_layout(hovermode="x unified", yaxis_tickformat=",.0f")
    fig.update_xaxes(tickformat="%d/%m")
    show_chart(fig, 330)
    st.caption(ZOOM_HINT)

    if not hr.empty:
        m = st.columns(4)
        m[0].metric("Thấp nhất", vnd(hr["price"].min()))
        m[1].metric("Trung bình", vnd(round(hr["price"].mean(), -3)))
        m[2].metric("Cao nhất", vnd(hr["price"].max()))
        m[3].metric("So với trung bình", f"{(p['price'] / hr['price'].mean() - 1) * 100:+.1f}%")

# ------------------------------------------------------------------ nơi bán + thay đổi giá
c1, c2 = st.columns([1.5, 1])
with c1.container(border=True):
    section("So sánh nơi bán", "cùng mã model hoặc tên gần giống")
    others = analysis.find_similar(latest, int(pid), top=8, min_score=0.75)
    rows = pd.concat([latest[latest["id"] == pid].assign(similarity=1.0, chenh_lech=0), others])
    rows = rows.sort_values("price")
    cheapest = rows["price"].min()
    html_rows = []
    for r in rows.itertuples():
        me = " (đang xem)" if r.id == pid else ""
        best = tag("Rẻ nhất", "good") if r.price == cheapest and len(rows) > 1 else ""
        diff = "" if r.id == pid else f'<span class="muted num">{"+" if r.price > p["price"] else ""}{vnd(r.price - p["price"])}</span>'
        html_rows.append(
            f'<tr><td style="padding:.45rem .3rem">{source_tag(r.source_name)}</td>'
            f'<td style="padding:.45rem .3rem;font-size:.8rem">{esc(r.name)}{me}</td>'
            f'<td style="padding:.45rem .3rem;text-align:right;white-space:nowrap" class="num">'
            f'<b>{vnd(r.price)}</b><br>{diff}</td><td style="padding:.45rem .3rem">{best}</td>'
            f'<td style="padding:.45rem .3rem"><a href="{esc(r.url)}" target="_blank">Mở</a></td></tr>')
    st.html('<table style="width:100%;border-collapse:collapse">' + "".join(html_rows) + "</table>")
    if len(rows) == 1:
        st.caption("Chưa tìm thấy model này ở nơi bán khác.")

with c2.container(border=True):
    section("Các lần thay đổi giá")
    changes = h.loc[h["price"].ne(h["price"].shift())].copy()
    changes["delta"] = changes["price"].diff().map(
        lambda v: "Giá đầu tiên" if pd.isna(v) else ("+" if v > 0 else "") + f"{v:,.0f}".replace(",", "."))
    changes = changes.sort_values("collected_at", ascending=False).head(12)
    data_table(changes[["collected_at", "price", "delta"]], hide_index=True, column_config={
        "collected_at": st.column_config.DatetimeColumn("Ngày", format="DD/MM/YYYY"),
        "price": st.column_config.NumberColumn("Giá (₫)", format="localized"),
        "delta": st.column_config.TextColumn("Thay đổi (₫)")})

# ------------------------------------------------------------------ cùng phân khúc
same = overview[(overview["segment"] == p["segment"]) & (overview["id"] != pid)].nsmallest(4, "price")
if not same.empty:
    section(f"Cùng phân khúc {p['segment']}", f"trung vị {vnd(p['segment_median'])}")
    product_grid(same, cols=4, key="seg")
