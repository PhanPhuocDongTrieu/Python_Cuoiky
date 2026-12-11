"""So sánh giá một sản phẩm giữa các nguồn (cửa hàng / website / dataset)."""
from __future__ import annotations

import pandas as pd

from .database import Database


def compare_sources(db: Database, product_id: int, days: int | None = 30) -> pd.DataFrame:
    """Bảng so sánh giá giữa các nguồn cho 1 sản phẩm.

    Cột: source, current_price, in_stock, diff_vs_best (VND), diff_pct (%),
    min_price / max_price / avg_price trong `days` ngày gần nhất, last_update, url, is_best.
    """
    hist = db.history(product_id=product_id)
    if hist.empty:
        return pd.DataFrame()
    if days:
        cutoff = hist["collected_at"].max() - pd.Timedelta(days=days)
        window = hist[hist["collected_at"] >= cutoff]
    else:
        window = hist

    latest = hist.sort_values("collected_at").groupby("source").tail(1).set_index("source")
    stats = window.groupby("source")["price"].agg(min_price="min", max_price="max", avg_price="mean")

    df = latest[["price", "in_stock", "collected_at", "url"]].rename(
        columns={"price": "current_price", "collected_at": "last_update"}).join(stats)
    df["avg_price"] = df["avg_price"].round(-3)

    in_stock = df[df["in_stock"] == 1]
    best = (in_stock if not in_stock.empty else df)["current_price"].min()
    df["diff_vs_best"] = df["current_price"] - best
    df["diff_pct"] = (df["diff_vs_best"] / best * 100).round(2)
    df["is_best"] = (df["current_price"] == best) & ((df["in_stock"] == 1) | in_stock.empty)
    df["in_stock"] = df["in_stock"].astype(bool)
    return df.reset_index().sort_values("current_price").reset_index(drop=True)


def price_matrix(db: Database, product_ids: list[int] | None = None) -> pd.DataFrame:
    """Bảng chéo: hàng = sản phẩm, cột = nguồn, giá trị = giá mới nhất."""
    latest = db.latest_prices()
    if product_ids is not None:
        latest = latest[latest["product_id"].isin(product_ids)]
    if latest.empty:
        return pd.DataFrame()
    m = latest.pivot_table(index="product", columns="source", values="price", aggfunc="last")
    m["Rẻ nhất tại"] = m.idxmin(axis=1)
    return m


def cheapest_source_ranking(db: Database) -> pd.DataFrame:
    """Xếp hạng nguồn: bao nhiêu sản phẩm mà nguồn đó đang bán rẻ nhất."""
    latest = db.latest_prices()
    if latest.empty:
        return pd.DataFrame(columns=["source", "cheapest_count", "avg_diff_pct"])
    best = latest.groupby("product_id")["price"].transform("min")
    latest = latest.assign(diff_pct=(latest["price"] - best) / best * 100)
    winners = latest[latest["price"] == best].groupby("source").size()
    out = latest.groupby("source").agg(products=("product_id", "nunique"), avg_diff_pct=("diff_pct", "mean"))
    out["cheapest_count"] = winners.reindex(out.index).fillna(0).astype(int)
    out["avg_diff_pct"] = out["avg_diff_pct"].round(2)
    return out.reset_index().sort_values("cheapest_count", ascending=False).reset_index(drop=True)
