"""Tìm kiếm sản phẩm theo từ khoá, hãng, cấu hình và khoảng giá."""
from __future__ import annotations

import unicodedata
from dataclasses import dataclass

import pandas as pd

from .database import Database


def normalize(text: str) -> str:
    """Bỏ dấu tiếng Việt + chữ thường để tìm kiếm không phân biệt dấu."""
    text = unicodedata.normalize("NFD", str(text))
    text = "".join(c for c in text if unicodedata.category(c) != "Mn")
    return text.replace("đ", "d").replace("Đ", "D").lower().strip()


@dataclass
class SearchQuery:
    keyword: str = ""
    brand: str | None = None
    min_price: float | None = None
    max_price: float | None = None
    min_ram: int | None = None
    source: str | None = None
    in_stock_only: bool = False
    sort_by: str = "best_price"  # best_price | name | saving


SORT_OPTIONS = {
    "best_price": ("best_price", True),
    "name": ("product", True),
    "saving": ("spread_pct", False),
}


def product_overview(db: Database) -> pd.DataFrame:
    """Mỗi sản phẩm 1 dòng: giá tốt nhất hiện tại, nơi bán rẻ nhất, số nguồn, chênh lệch."""
    latest = db.latest_prices()
    if latest.empty:
        return pd.DataFrame(columns=["product_id", "product", "brand", "cpu", "ram_gb", "storage_gb",
                                     "screen_inch", "best_price", "best_source", "max_price",
                                     "n_sources", "spread_pct", "in_stock", "sources"])
    # Ưu tiên nguồn còn hàng khi chọn giá tốt nhất
    latest = latest.sort_values(["product_id", "in_stock", "price"], ascending=[True, False, True])
    rows = []
    for pid, g in latest.groupby("product_id", sort=False):
        best = g.iloc[0]
        rows.append({
            "product_id": pid, "product": best["product"], "brand": best["brand"],
            "cpu": best["cpu"], "ram_gb": best["ram_gb"], "storage_gb": best["storage_gb"],
            "screen_inch": best["screen_inch"],
            "best_price": best["price"], "best_source": best["source"],
            "max_price": g["price"].max(), "n_sources": g["source"].nunique(),
            "spread_pct": round((g["price"].max() - g["price"].min()) / g["price"].min() * 100, 2),
            "in_stock": bool(g["in_stock"].any()),
            "sources": ", ".join(sorted(g["source"].unique())),
        })
    return pd.DataFrame(rows)


def search(db: Database, q: SearchQuery | None = None, **kwargs) -> pd.DataFrame:
    """Tìm sản phẩm. Có thể truyền SearchQuery hoặc tham số rời: search(db, keyword='dell')."""
    q = q or SearchQuery(**kwargs)
    df = product_overview(db)
    if df.empty:
        return df

    if q.keyword:
        # mọi từ trong từ khoá đều phải xuất hiện (tên, hãng hoặc CPU)
        haystack = (df["product"].fillna("") + " " + df["brand"].fillna("") + " " + df["cpu"].fillna(""))
        haystack = haystack.map(normalize)
        for word in normalize(q.keyword).split():
            df = df[haystack.loc[df.index].str.contains(word, regex=False)]
    if q.brand:
        df = df[df["brand"].fillna("").map(normalize) == normalize(q.brand)]
    if q.min_price is not None:
        df = df[df["best_price"] >= q.min_price]
    if q.max_price is not None:
        df = df[df["best_price"] <= q.max_price]
    if q.min_ram is not None:
        df = df[df["ram_gb"].fillna(0) >= q.min_ram]
    if q.source:
        df = df[df["sources"].str.contains(q.source, case=False, regex=False)]
    if q.in_stock_only:
        df = df[df["in_stock"]]

    col, asc = SORT_OPTIONS.get(q.sort_by, SORT_OPTIONS["best_price"])
    return df.sort_values(col, ascending=asc).reset_index(drop=True)


def find_product(db: Database, text: str) -> int | None:
    """Tìm id sản phẩm khớp nhất với chuỗi người dùng nhập (đúng tên hoặc chứa từ khoá)."""
    pid = db.get_product_id(text)
    if pid is not None:
        return pid
    res = search(db, keyword=text, sort_by="name")
    return int(res.iloc[0]["product_id"]) if not res.empty else None
