"""Biểu đồ biến động giá.

- Plotly (tương tác) cho dashboard Streamlit.
- Matplotlib (ảnh PNG) cho lệnh xuất biểu đồ ở CLI / báo cáo.
"""
from __future__ import annotations

from pathlib import Path

import pandas as pd

from . import analysis, config

PALETTE = ["#2563eb", "#f97316", "#16a34a", "#9333ea", "#dc2626", "#0891b2", "#ca8a04"]
LOW_COLOR, HIGH_COLOR = "#16a34a", "#dc2626"


def vnd(x: float) -> str:
    """15990000 -> '15.990.000 ₫'"""
    return f"{x:,.0f} ₫".replace(",", ".")


# ------------------------------------------------------------------ Plotly
def price_history_figure(hist: pd.DataFrame, title: str = "", show_ma: bool = False,
                         show_best: bool = True, show_anomalies: bool = True):
    """Đường giá theo thời gian của từng nguồn, đánh dấu điểm giá cao/thấp bất thường."""
    import plotly.graph_objects as go

    fig = go.Figure()
    if hist.empty:
        fig.update_layout(title="Chưa có dữ liệu")
        return fig
    sources = sorted(hist["source"].unique())
    ind = analysis.add_indicators(hist) if show_ma else None
    for i, src in enumerate(sources):
        h = hist[hist["source"] == src].sort_values("collected_at")
        color = PALETTE[i % len(PALETTE)]
        fig.add_trace(go.Scatter(
            x=h["collected_at"], y=h["price"], mode="lines", name=src, line=dict(color=color, width=2),
            hovertemplate="%{x|%d/%m/%Y}<br>" + src + ": %{y:,.0f} ₫<extra></extra>"))
        if show_ma:
            m = ind[ind["source"] == src]
            fig.add_trace(go.Scatter(
                x=m["collected_at"], y=m["ma"], mode="lines", name=f"{src} – TB {config.MOVING_AVG_WINDOW} ngày",
                line=dict(color=color, width=1, dash="dot"), opacity=0.7, hoverinfo="skip"))
    if show_best and len(sources) > 1:
        best = analysis.daily_best_price(hist)
        fig.add_trace(go.Scatter(
            x=best["date"], y=best["best_price"], mode="lines", name="Giá tốt nhất",
            line=dict(color="#111827", width=1.5, dash="dash"),
            customdata=best["source"],
            hovertemplate="%{x|%d/%m/%Y}<br>Tốt nhất: %{y:,.0f} ₫ (%{customdata})<extra></extra>"))
    if show_anomalies:
        an = analysis.detect_anomalies(hist)
        for kind, color, symbol in ((analysis.LOW, LOW_COLOR, "triangle-down"),
                                    (analysis.HIGH, HIGH_COLOR, "triangle-up")):
            a = an[an["kind"] == kind]
            if not a.empty:
                fig.add_trace(go.Scatter(
                    x=a["collected_at"], y=a["price"], mode="markers", name=kind,
                    marker=dict(color=color, size=11, symbol=symbol, line=dict(width=1, color="white")),
                    customdata=a[["source", "pct_vs_base"]],
                    hovertemplate="%{x|%d/%m/%Y}<br>%{customdata[0]}: %{y:,.0f} ₫"
                                  "<br>so với mức thường: %{customdata[1]:+.1f}%<extra>" + kind + "</extra>"))
    fig.update_layout(
        title=title, hovermode="x unified", height=460, margin=dict(l=10, r=10, t=50, b=10),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, x=0),
        yaxis=dict(title="Giá (VND)", tickformat=",.0f"), xaxis=dict(title=""))
    return fig


def compare_bar_figure(cmp: pd.DataFrame, title: str = "So sánh giá hiện tại giữa các nguồn"):
    import plotly.graph_objects as go

    if cmp.empty:
        return go.Figure()
    colors = [LOW_COLOR if b else ("#9ca3af" if not s else PALETTE[0])
              for b, s in zip(cmp["is_best"], cmp["in_stock"])]
    fig = go.Figure(go.Bar(
        x=cmp["source"], y=cmp["current_price"], marker_color=colors,
        text=[vnd(p) for p in cmp["current_price"]], textposition="outside",
        error_y=dict(type="data", symmetric=False,
                     array=cmp["max_price"] - cmp["current_price"],
                     arrayminus=cmp["current_price"] - cmp["min_price"], color="#6b7280"),
        hovertemplate="%{x}: %{y:,.0f} ₫<extra></extra>"))
    fig.update_layout(title=title, height=380, margin=dict(l=10, r=10, t=50, b=10),
                      yaxis=dict(tickformat=",.0f", title="Giá (VND)"))
    return fig


def brand_price_figure(overview: pd.DataFrame):
    """Giá tốt nhất của các sản phẩm, nhóm theo hãng (box plot)."""
    import plotly.express as px

    fig = px.box(overview, x="brand", y="best_price", points="all", hover_name="product",
                 color="brand", color_discrete_sequence=PALETTE)
    fig.update_layout(showlegend=False, height=380, margin=dict(l=10, r=10, t=40, b=10),
                      title="Phân bố giá theo hãng", yaxis=dict(tickformat=",.0f", title="Giá (VND)"),
                      xaxis_title="")
    return fig


def market_trend_figure(hist: pd.DataFrame):
    """Chỉ số giá trung bình thị trường theo ngày (mỗi sản phẩm lấy giá thấp nhất/ngày, chuẩn hoá = 100)."""
    import plotly.graph_objects as go

    if hist.empty:
        return go.Figure()
    h = hist.assign(date=hist["collected_at"].dt.normalize())
    daily = h.groupby(["product_id", "date"])["price"].min().reset_index()
    first = daily.sort_values("date").groupby("product_id")["price"].transform("first")
    daily["index"] = daily["price"] / first * 100
    idx = daily.groupby("date")["index"].mean().reset_index()
    idx["smooth"] = idx["index"].rolling(config.MOVING_AVG_WINDOW, min_periods=1).mean()
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=idx["date"], y=idx["index"], mode="lines", name="Theo ngày",
                             line=dict(color=PALETTE[0], width=1), opacity=0.45,
                             hovertemplate="%{x|%d/%m/%Y}: %{y:.1f}<extra></extra>"))
    fig.add_trace(go.Scatter(x=idx["date"], y=idx["smooth"], mode="lines",
                             name=f"TB {config.MOVING_AVG_WINDOW} ngày", line=dict(color=PALETTE[0], width=3),
                             hovertemplate="%{x|%d/%m/%Y}: %{y:.1f}<extra></extra>"))
    fig.update_layout(legend=dict(orientation="h", yanchor="top", y=0.99, xanchor="right", x=0.99))
    lo, hi = idx["index"].min(), idx["index"].max()
    fig.update_layout(title="Chỉ số giá laptop (ngày đầu = 100)", height=320,
                      margin=dict(l=10, r=10, t=50, b=10),
                      yaxis=dict(range=[lo - 2, hi + 2], title="Chỉ số"))
    return fig


# ------------------------------------------------------------------ Matplotlib
def save_history_png(hist: pd.DataFrame, path: str | Path, title: str = "") -> Path:
    """Xuất biểu đồ biến động giá ra file PNG (dùng cho báo cáo)."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.ticker import FuncFormatter

    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fig, ax = plt.subplots(figsize=(11, 5.5))
    for i, src in enumerate(sorted(hist["source"].unique())):
        h = hist[hist["source"] == src].sort_values("collected_at")
        ax.plot(h["collected_at"], h["price"], label=src, color=PALETTE[i % len(PALETTE)], linewidth=1.8)
    an = analysis.detect_anomalies(hist)
    for kind, color, marker in ((analysis.LOW, LOW_COLOR, "v"), (analysis.HIGH, HIGH_COLOR, "^")):
        a = an[an["kind"] == kind]
        if not a.empty:
            ax.scatter(a["collected_at"], a["price"], color=color, marker=marker, s=60, zorder=5, label=kind)
    ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v / 1e6:.1f}tr"))
    ax.set_title(title or "Biến động giá")
    ax.set_ylabel("Giá (triệu VND)")
    ax.grid(alpha=0.3)
    ax.legend(loc="best")
    fig.autofmt_xdate()
    fig.tight_layout()
    fig.savefig(path, dpi=130)
    plt.close(fig)
    return path
