"""Xuất biểu đồ biến động giá ra ảnh PNG bằng Matplotlib (dùng cho CLI và báo cáo).

Giao diện Streamlit dùng Plotly (tương tác); module này cho bản tĩnh để chèn vào báo cáo.
"""
from __future__ import annotations

from pathlib import Path

import pandas as pd

from . import analysis

LINE, LOW, HIGH, GRID = "#257de0", "#0a7d32", "#c8331a", "#e3e6eb"


def save_history_png(history: pd.DataFrame, path: str | Path, title: str = "") -> Path:
    """Đường giá bán + giá niêm yết của 1 sản phẩm, đánh dấu các điểm giá bất thường."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.dates as mdates
    import matplotlib.pyplot as plt
    from matplotlib.ticker import FuncFormatter

    h = history.sort_values("collected_at")
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)

    fig, ax = plt.subplots(figsize=(10, 4.8))
    if h["original_price"].notna().any():
        ax.step(h["collected_at"], h["original_price"], where="post", color="#b8bec8",
                linewidth=1.2, linestyle=":", label="Giá niêm yết")
    ax.step(h["collected_at"], h["price"], where="post", color=LINE, linewidth=2, label="Giá bán")
    an = analysis.detect_anomalies(h)
    for kind, color, marker in ((analysis.LOW_POINT, LOW, "v"), (analysis.HIGH_POINT, HIGH, "^")):
        a = an[an["kind"] == kind]
        if not a.empty:
            ax.scatter(a["collected_at"], a["price"], color=color, marker=marker, s=55, zorder=5,
                       edgecolor="white", linewidth=0.8, label=kind)

    ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v / 1e6:.1f} tr"))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%d/%m"))
    ax.set_title(title or "Biến động giá", loc="left", fontsize=12, fontweight="bold")
    ax.grid(axis="y", color=GRID)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.08), frameon=False, ncol=4, fontsize=9)
    if "origin" in h.columns and (h["origin"] == "simulated").any():
        ax.text(1, 1.02, "Có dữ liệu mô phỏng", transform=ax.transAxes, ha="right", fontsize=9, color=HIGH)
    fig.tight_layout()
    fig.savefig(path, dpi=130)
    plt.close(fig)
    return path
