"""Phân tích lịch sử giá và phát hiện giá cao / thấp bất thường.

Ba cách phát hiện được dùng kết hợp:
1. So với trung bình trượt N ngày trước đó: lệch >= DROP_ALERT_PCT / RISE_ALERT_PCT.
2. Z-score so với các ngày trước đó: |z| >= ZSCORE_THRESHOLD.
3. So với toàn bộ lịch sử: chạm đáy (thấp nhất) hoặc đỉnh (cao nhất) từ trước tới nay.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import config
from .database import Database

LOW, HIGH = "Giá thấp", "Giá cao"


# ------------------------------------------------------------ thống kê
def product_stats(db: Database, product_id: int | None = None) -> pd.DataFrame:
    """Thống kê theo (sản phẩm, nguồn): hiện tại, thấp nhất, cao nhất, trung bình, độ lệch chuẩn, % thay đổi."""
    hist = db.history(product_id=product_id)
    if hist.empty:
        return pd.DataFrame()
    hist = hist.sort_values("collected_at")
    g = hist.groupby(["product_id", "product", "source"])
    out = g["price"].agg(first="first", current="last", min="min", max="max", mean="mean", std="std",
                         n_points="count").reset_index()
    out["change_pct"] = ((out["current"] - out["first"]) / out["first"] * 100).round(2)
    out["vs_min_pct"] = ((out["current"] - out["min"]) / out["min"] * 100).round(2)
    out["mean"] = out["mean"].round(-3)
    out["std"] = out["std"].fillna(0).round(-3)
    out["volatility_pct"] = (out["std"] / out["mean"] * 100).round(2)
    out["level"] = [price_level(c, lo, hi) for c, lo, hi in zip(out["current"], out["min"], out["max"])]
    return out


def price_level(current: float, low: float, high: float) -> str:
    """Xếp mức giá hiện tại trong khoảng [thấp nhất, cao nhất] đã ghi nhận."""
    if high <= low:
        return "Ổn định"
    pos = (current - low) / (high - low)
    if pos <= 0.25:
        return "Giá tốt"
    if pos >= 0.75:
        return "Giá cao"
    return "Bình thường"


def daily_best_price(hist: pd.DataFrame) -> pd.DataFrame:
    """Giá thấp nhất mỗi ngày trên mọi nguồn (đường 'giá tốt nhất thị trường')."""
    if hist.empty:
        return pd.DataFrame(columns=["date", "best_price", "source"])
    h = hist.assign(date=hist["collected_at"].dt.normalize())
    idx = h.groupby("date")["price"].idxmin()
    return h.loc[idx, ["date", "price", "source"]].rename(columns={"price": "best_price"}).reset_index(drop=True)


def add_indicators(hist: pd.DataFrame, window: int = config.MOVING_AVG_WINDOW) -> pd.DataFrame:
    """Thêm các cột chỉ báo cho từng (sản phẩm, nguồn), chỉ dùng các điểm TRƯỚC điểm đang xét:

    - ma:          trung bình trượt `window` điểm (để vẽ biểu đồ)
    - baseline:    trung vị `2*window` điểm — mức giá "bình thường", ít bị kéo lệch bởi
                   vài ngày khuyến mãi nên không báo nhầm "giá cao" khi hết khuyến mãi
    - pct_vs_base: % chênh lệch so với baseline
    - zscore:      số độ lệch chuẩn so với baseline
    """
    if hist.empty:
        return hist.assign(ma=[], baseline=[], pct_vs_base=[], zscore=[])
    h = hist.sort_values("collected_at").copy()
    keys = [h["product_id"], h["source"]]
    prev = h.groupby(["product_id", "source"])["price"].shift(1)
    roll = lambda n, mp, fn: prev.groupby(keys).transform(  # noqa: E731
        lambda s: getattr(s.rolling(n, min_periods=mp), fn)())
    h["ma"] = roll(window, max(2, window // 2), "mean")
    h["baseline"] = roll(window * 2, max(3, window // 2), "median")
    sd = roll(window * 2, window, "std")
    h["pct_vs_base"] = ((h["price"] - h["baseline"]) / h["baseline"] * 100).round(2)
    h["zscore"] = ((h["price"] - h["baseline"]) / sd.replace(0, np.nan)).round(2)
    return h


def detect_anomalies(hist: pd.DataFrame, drop_pct: float = config.DROP_ALERT_PCT,
                     rise_pct: float = config.RISE_ALERT_PCT,
                     z_thr: float = config.ZSCORE_THRESHOLD) -> pd.DataFrame:
    """Mọi điểm giá bất thường trong lịch sử (dùng để đánh dấu trên biểu đồ)."""
    h = add_indicators(hist)
    if h.empty:
        return h.assign(kind=[])
    pct, z = h["pct_vs_base"], h["zscore"]
    low = (pct <= -drop_pct) | ((z <= -z_thr) & (pct <= -drop_pct / 2))
    high = (pct >= rise_pct) | ((z >= z_thr) & (pct >= rise_pct / 2))
    h["kind"] = np.where(low, LOW, np.where(high, HIGH, ""))
    return h[h["kind"] != ""].reset_index(drop=True)


def current_alerts(db: Database, product_id: int | None = None) -> pd.DataFrame:
    """Cảnh báo cho giá MỚI NHẤT của từng (sản phẩm, nguồn).

    Cột: product, source, price, kind (Giá thấp / Giá cao), reason, pct_vs_base, collected_at.
    """
    hist = db.history(product_id=product_id)
    if hist.empty:
        return pd.DataFrame(columns=["product_id", "product", "source", "price", "kind", "reason",
                                     "pct_vs_base", "collected_at", "url"])
    h = add_indicators(hist)
    rows = []
    for (pid, src), g in h.groupby(["product_id", "source"]):
        if len(g) < 3:
            continue
        last, before = g.iloc[-1], g.iloc[:-1]
        reasons_low, reasons_high = [], []
        if last["price"] < before["price"].min():
            reasons_low.append("thấp nhất từ trước tới nay")
        if last["price"] > before["price"].max():
            reasons_high.append("cao nhất từ trước tới nay")
        pct, z = last["pct_vs_base"], last["zscore"]
        days = config.MOVING_AVG_WINDOW * 2
        if pd.notna(pct) and pct <= -config.DROP_ALERT_PCT:
            reasons_low.append(f"thấp hơn mức thường ({days} ngày) {abs(pct):.1f}%")
        if pd.notna(pct) and pct >= config.RISE_ALERT_PCT:
            reasons_high.append(f"cao hơn mức thường ({days} ngày) {pct:.1f}%")
        if pd.notna(z) and abs(z) >= config.ZSCORE_THRESHOLD and not (reasons_low or reasons_high):
            if z < 0 and pct <= -config.DROP_ALERT_PCT / 2:
                reasons_low.append(f"z-score {z:+.1f} ({pct:+.1f}%)")
            elif z > 0 and pct >= config.RISE_ALERT_PCT / 2:
                reasons_high.append(f"z-score {z:+.1f} ({pct:+.1f}%)")
        for kind, reasons in ((LOW, reasons_low), (HIGH, reasons_high)):
            if reasons:
                rows.append({"product_id": pid, "product": last["product"], "source": src,
                             "price": last["price"], "kind": kind, "reason": "; ".join(reasons),
                             "pct_vs_base": pct, "collected_at": last["collected_at"], "url": last["url"]})
    df = pd.DataFrame(rows)
    if df.empty:
        return pd.DataFrame(columns=["product_id", "product", "source", "price", "kind", "reason",
                                     "pct_vs_base", "collected_at", "url"])
    return df.sort_values(["kind", "pct_vs_base"]).reset_index(drop=True)


def best_deals(db: Database, top: int = 10) -> pd.DataFrame:
    """Sản phẩm đang có giá tốt nhất so với lịch sử của chính nó (gần đáy nhất)."""
    st = product_stats(db)
    if st.empty:
        return st
    st = st[st["max"] > st["min"]].copy()
    st["position_pct"] = ((st["current"] - st["min"]) / (st["max"] - st["min"]) * 100).round(1)
    st["saving_vs_mean"] = (st["mean"] - st["current"]).round(-3)
    return st.sort_values(["position_pct", "saving_vs_mean"], ascending=[True, False]).head(top).reset_index(drop=True)


def market_summary(db: Database) -> dict:
    """Số liệu tổng quan cho dashboard."""
    latest = db.latest_prices()
    counts = db.counts()
    if latest.empty:
        return {**counts, "avg_price": 0, "last_update": None, "low_alerts": 0, "high_alerts": 0}
    alerts = current_alerts(db)
    return {
        **counts,
        "avg_price": float(latest.groupby("product_id")["price"].min().mean()),
        "last_update": latest["collected_at"].max(),
        "low_alerts": int((alerts["kind"] == LOW).sum()),
        "high_alerts": int((alerts["kind"] == HIGH).sum()),
    }
