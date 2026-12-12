"""Thành phần giao diện dùng chung: CSS, template biểu đồ, thẻ sản phẩm, nhãn."""
from __future__ import annotations

import html

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from src.analysis import BAD_SIGNALS, GOOD_SIGNALS

SOURCE_COLORS = {
    "FPT Shop": "#257de0",
    "Thế Giới Di Động": "#f47230",
    "Tiki": "#00b894",
    "Nhập tay": "#6a4ce2",
}

CSS = """
<style>
.block-container {max-width: 1280px; padding-top: 4.2rem; padding-bottom: 3rem;}
[data-testid="stDecoration"] {display: none;}
[data-testid="stMetricValue"], .num {font-variant-numeric: tabular-nums;}
[data-testid="stMetricLabel"] p {color: #5b6472; font-size: .8rem; font-weight: 500;}
hr {margin: .6rem 0 !important;}

.page-head {display:flex; align-items:flex-end; justify-content:space-between; gap:1rem;
            margin: 0 0 .9rem 0; padding-bottom:.7rem; border-bottom:1px solid #e3e6eb;}
.page-head h1 {font-size:1.45rem; font-weight:700; margin:0; padding:0; letter-spacing:-.01em;}
.page-head .sub {color:#5b6472; font-size:.85rem; margin-top:.15rem;}
.page-head .meta {color:#5b6472; font-size:.78rem; text-align:right; white-space:nowrap;}

.section-title {font-size:.95rem; font-weight:600; margin:.2rem 0 .5rem 0; color:#161b22;}
.section-title small {font-weight:400; color:#6b7280; margin-left:.4rem;}

.tag {display:inline-flex; align-items:center; gap:.3rem; padding:.08rem .45rem; border-radius:4px;
      font-size:.72rem; font-weight:500; line-height:1.35rem; white-space:nowrap;}
.tag.good {background:#e7f4ec; color:#0a7d32;}
.tag.bad {background:#fbeae7; color:#b42d16;}
.tag.neutral {background:#eef1f5; color:#4b5563;}
.tag.sale {background:#fdf0e8; color:#b4480b;}
.tag .dot {width:7px; height:7px; border-radius:50%; display:inline-block;}

.pcard {display:flex; flex-direction:column; gap:.35rem;}
.pcard .img {height:150px; display:flex; align-items:center; justify-content:center;
             background:#fff; border-radius:6px;}
.pcard .img img {max-height:140px; max-width:100%; object-fit:contain;}
.pcard .name {font-size:.83rem; font-weight:500; line-height:1.15rem; height:2.3rem; overflow:hidden;
              display:-webkit-box; -webkit-line-clamp:2; -webkit-box-orient:vertical; color:#161b22;}
.pcard .price {font-size:1.05rem; font-weight:700; color:#161b22; font-variant-numeric:tabular-nums;
               white-space:nowrap; overflow:hidden; text-overflow:ellipsis;}
.pcard .sub {display:flex; align-items:center; gap:.35rem; height:1.25rem; white-space:nowrap; overflow:hidden;}
.pcard .old {font-size:.75rem; color:#8a93a0; text-decoration:line-through; font-weight:400;}
.pcard .row {display:flex; gap:.3rem; flex-wrap:wrap; align-content:flex-start; overflow:hidden; height:2.9rem;}
.pcard .delta-down {color:#0a7d32; font-size:.75rem; font-weight:600;}
.pcard .delta-up {color:#b42d16; font-size:.75rem; font-weight:600;}

.hero-price {font-size:2rem; font-weight:700; line-height:2.3rem; font-variant-numeric:tabular-nums;}
.hero-old {color:#8a93a0; text-decoration:line-through; font-size:.95rem; margin-left:.5rem;}
.spec-chips {display:flex; gap:.35rem; flex-wrap:wrap; margin:.35rem 0 .6rem 0;}
.spec-chips span {border:1px solid #e3e6eb; border-radius:4px; padding:.05rem .45rem; font-size:.75rem; color:#3b4350;}
.crumb {font-size:.78rem; color:#6b7280; margin-bottom:.3rem;}
[data-testid="stColumn"]:last-child [data-testid="stButtonGroup"] {display:flex; justify-content:flex-end;}
.muted {color:#6b7280; font-size:.8rem;}
</style>
"""


def inject_css() -> None:
    st.html(CSS)


# ------------------------------------------------------------------ text helpers
def vnd(x) -> str:
    if x is None or pd.isna(x):
        return "—"
    return f"{x:,.0f}₫".replace(",", ".")


def millions(x) -> str:
    if x is None or pd.isna(x):
        return "—"
    return f"{x / 1e6:,.1f} tr".replace(",", "X").replace(".", ",").replace("X", ".")


def esc(text) -> str:
    return html.escape(str(text if text is not None else ""))


def thumb(url: str | None, size: int = 300) -> str:
    """Ảnh FPT Shop hỗ trợ resize qua CDN -> tải nhanh hơn ~50 lần."""
    if not url:
        return ""
    if "cdn2.fptshop.com.vn/unsafe/" in url and "/unsafe/" + str(size) not in url:
        return url.replace("/unsafe/", f"/unsafe/{size}x0/filters:format(webp):quality(80)/", 1)
    return url


def tag(text: str, kind: str = "neutral") -> str:
    return f'<span class="tag {kind}">{esc(text)}</span>'


def signal_kind(signal: str | None) -> str:
    if signal in GOOD_SIGNALS:
        return "good"
    if signal in BAD_SIGNALS:
        return "bad"
    return "neutral"


def signal_tag(signal: str | None) -> str:
    if not signal or signal in ("Bình thường", "Chưa đủ dữ liệu", "Phân khúc ít mẫu"):
        return ""
    return tag(signal, signal_kind(signal))


SHORT_NAMES = {"Thế Giới Di Động": "TGDĐ"}


def source_tag(source: str, short: bool = False) -> str:
    color = SOURCE_COLORS.get(source, "#9ca3af")
    label = SHORT_NAMES.get(source, source) if short else source
    return (f'<span class="tag neutral" title="{esc(source)}"><span class="dot" style="background:{color}">'
            f'</span>{esc(label)}</span>')


def page_header(title: str, subtitle: str | None = None, meta: str | None = None) -> None:
    sub = f'<div class="sub">{esc(subtitle)}</div>' if subtitle else ""
    right = f'<div class="meta">{meta}</div>' if meta else ""
    st.html(f'<div class="page-head"><div><h1>{esc(title)}</h1>{sub}</div>{right}</div>')


def section(title: str, note: str | None = None) -> None:
    small = f"<small>{esc(note)}</small>" if note else ""
    st.html(f'<div class="section-title">{esc(title)}{small}</div>')


# ------------------------------------------------------------------ product card
def product_card_html(p) -> str:
    discount = p.get("discount_pct")
    sub = []
    if pd.notna(p.get("original_price")) and p["original_price"] > p["price"]:
        sub.append(f'<span class="old">{vnd(p["original_price"])}</span>')
    if pd.notna(discount) and discount >= 1:
        sub.append(tag(f"-{discount:.0f}%", "sale"))
    tags = [source_tag(p["source_name"], short=True)]
    sig = signal_tag(p.get("history_signal"))
    if sig:
        tags.append(sig)
    delta = ""
    chg = p.get("change_pct")
    if pd.notna(chg) and abs(chg) >= 0.1:
        cls = "delta-down" if chg < 0 else "delta-up"
        arrow = "▼" if chg < 0 else "▲"
        delta = f'<span class="{cls}">{arrow} {abs(chg):.1f}%</span>'
    img = thumb(p.get("image_url"))
    img_html = f'<img src="{esc(img)}" loading="lazy" alt="">' if img else '<span class="muted">Không có ảnh</span>'
    return (
        f'<div class="pcard"><div class="img">{img_html}</div>'
        f'<div class="name" title="{esc(p["name"])}">{esc(p["name"])}</div>'
        f'<div class="price">{vnd(p["price"])}</div>'
        f'<div class="sub">{"".join(sub)}{delta}</div>'
        f'<div class="row">{"".join(tags)}</div></div>'
    )


def open_product(pid: int) -> None:
    st.switch_page("views/product.py", query_params={"id": str(int(pid))})


def product_grid(df: pd.DataFrame, cols: int = 4, key: str = "grid") -> None:
    rows = [df.iloc[i:i + cols] for i in range(0, len(df), cols)]
    for chunk in rows:
        columns = st.columns(cols)
        for col, (_, p) in zip(columns, chunk.iterrows()):
            with col.container(border=True):
                st.html(product_card_html(p))
                if st.button("Xem lịch sử giá", key=f"{key}_{p['id']}", width="stretch"):
                    open_product(p["id"])


# ------------------------------------------------------------------ tables
def data_table(df: pd.DataFrame, column_config: dict | None = None, **kwargs):
    """st.dataframe với mặc định thống nhất: ẩn index, ô trống hiển thị "—", hàng cao vừa phải."""
    kwargs.setdefault("hide_index", True)
    kwargs.setdefault("placeholder", "—")
    kwargs.setdefault("row_height", 36)
    return st.dataframe(df, column_config=column_config, **kwargs)


# ------------------------------------------------------------------ charts
CHART_TEMPLATE = go.layout.Template(layout=dict(
    font=dict(family="Be Vietnam Pro, sans-serif", size=12, color="#3b4350"),
    paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
    colorway=list(SOURCE_COLORS.values()),
    separators=",.",
    xaxis=dict(showgrid=False, linecolor="#d5d9df", ticks="outside", tickcolor="#d5d9df", automargin=True),
    yaxis=dict(gridcolor="#eef0f3", zeroline=False, linecolor="rgba(0,0,0,0)", automargin=True),
    hoverlabel=dict(bgcolor="white", bordercolor="#d5d9df", font=dict(color="#161b22", size=12)),
    legend=dict(orientation="h", yanchor="bottom", y=1.0, x=0, title_text="", font=dict(size=12)),
    margin=dict(l=8, r=12, t=28, b=8, pad=4),
    bargap=0.25,
))


def hex_rgba(color: str, alpha: float) -> str:
    c = color.lstrip("#")
    return f"rgba({int(c[0:2], 16)},{int(c[2:4], 16)},{int(c[4:6], 16)},{alpha})"


def price_range_figure(df: pd.DataFrame, by: str) -> go.Figure:
    """Khoảng giá theo nhóm (thay cho box plot): dải nhạt = 10–90% sản phẩm, dải đậm = 50% ở giữa,
    vạch trắng = trung vị (có ghi số). Không vẽ từng điểm ngoại lai để biểu đồ gọn, dễ đọc."""
    g = df.groupby(by)["price"]
    s = pd.DataFrame({"p10": g.quantile(.1), "p25": g.quantile(.25), "med": g.median(),
                      "p75": g.quantile(.75), "p90": g.quantile(.9), "n": g.size()}) / 1e6
    s["n"] = s["n"] * 1e6
    s = s.sort_values("med")
    names = list(s.index)
    colors = [SOURCE_COLORS.get(n, "#257de0") for n in names]
    fig = go.Figure()
    fig.add_trace(go.Bar(y=names, x=s["p90"] - s["p10"], base=s["p10"], orientation="h", width=0.5,
                         marker=dict(color=[hex_rgba(c, .18) for c in colors], cornerradius=4),
                         hoverinfo="skip", showlegend=False))
    fig.add_trace(go.Bar(y=names, x=s["p75"] - s["p25"], base=s["p25"], orientation="h", width=0.5,
                         marker=dict(color=colors, cornerradius=4),
                         customdata=s[["p25", "p75", "med", "n"]].values,
                         hovertemplate="<b>%{y}</b><br>Trung vị %{customdata[2]:.1f} tr<br>"
                                       "50% sản phẩm: %{customdata[0]:.1f}–%{customdata[1]:.1f} tr<br>"
                                       "%{customdata[3]:.0f} mẫu<extra></extra>", showlegend=False))
    fig.add_trace(go.Scatter(y=names, x=s["med"], mode="markers",
                             marker=dict(symbol="line-ns", size=20, line=dict(color="white", width=3)),
                             hoverinfo="skip", showlegend=False))
    # nhãn đặt ngoài dải, bên phải: "27,5 tr · 655 mẫu"
    fig.add_trace(go.Scatter(y=names, x=s["p90"], mode="text", textposition="middle right",
                             text=[f"  <b>{m:.1f} tr</b> · {n:.0f} mẫu".replace(".", ",")
                                   for m, n in zip(s["med"], s["n"])],
                             textfont=dict(size=11, color="#3b4350"), hoverinfo="skip", showlegend=False))
    fig.update_layout(barmode="overlay", bargap=0.45,
                      xaxis=dict(title=None, ticksuffix=" tr", showgrid=True, gridcolor="#eef0f3",
                                 range=[0, s["p90"].max() * 1.45]),
                      yaxis=dict(title=None, showgrid=False, ticks="", linecolor="rgba(0,0,0,0)"))
    return fig


def show_chart(fig: go.Figure, height: int = 320) -> None:
    fig.update_layout(template=CHART_TEMPLATE, height=height)
    st.plotly_chart(fig, theme=None, width="stretch", config={"displayModeBar": False})
