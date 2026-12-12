"""Nạp dữ liệu (có cache), bộ lọc, chọn sản phẩm – dùng chung cho các trang."""
from __future__ import annotations

import pandas as pd
import streamlit as st

from src import analysis, db
from src.processing import strip_accents
from views.ui import vnd

SIM_KEY = "show_simulated"   # trạng thái thường (không phải widget) để giữ qua các trang


def include_sim() -> bool:
    return st.session_state.setdefault(SIM_KEY, True)


@st.cache_data(ttl=300, show_spinner=False)
def load_data(include_simulated: bool):
    latest = db.load_latest()
    history = db.load_history(include_simulated)
    overview = analysis.build_overview(latest, history)
    return latest, history, overview


def get_data():
    return load_data(include_sim())


def refresh() -> None:
    """Gọi sau mọi thao tác ghi CSDL để xóa cache."""
    load_data.clear()


def last_update() -> str:
    logs = db.query_df("SELECT MAX(finished_at) AS t FROM crawl_logs WHERE status = 'ok'")
    t = logs["t"].iloc[0] if not logs.empty else None
    return pd.to_datetime(t).strftime("%H:%M %d/%m/%Y") if t else "chưa có"


def header_meta(history: pd.DataFrame) -> str:
    meta = f"Cập nhật {last_update()}"
    if include_sim() and not history.empty and (history["origin"] == "simulated").any():
        meta += '<br><span class="tag bad">Đang hiển thị dữ liệu mô phỏng</span>'
    return meta


def search_mask(names: pd.Series, text: str) -> pd.Series:
    """Tìm không phân biệt hoa thường / dấu; mọi từ trong ô tìm kiếm đều phải xuất hiện."""
    if not text.strip():
        return pd.Series(True, index=names.index)
    norm = names.fillna("").map(lambda s: strip_accents(s).lower())
    mask = pd.Series(True, index=names.index)
    for word in strip_accents(text).lower().split():
        mask &= norm.str.contains(word, regex=False)
    return mask


def filter_bar(df: pd.DataFrame, key: str, with_price: bool = True) -> pd.DataFrame:
    """Hàng bộ lọc phía trên nội dung: nguồn, hãng, CPU, RAM, khoảng giá."""
    if df.empty:
        return df
    cols = st.columns([1, 1, 1.2, 0.8, 1.6] if with_price else [1, 1, 1.2, 0.8])
    sources = cols[0].multiselect("Nơi bán", sorted(df["source_name"].unique()), key=f"{key}_src",
                                  placeholder="Tất cả")
    brands = cols[1].multiselect("Hãng", sorted(df["brand"].dropna().unique()), key=f"{key}_brand",
                                 placeholder="Tất cả")
    cpus = cols[2].multiselect("CPU", sorted(df["cpu"].dropna().unique()), key=f"{key}_cpu",
                               placeholder="Tất cả")
    rams = cols[3].multiselect("RAM", sorted(df["ram_gb"].dropna().astype(int).unique()), key=f"{key}_ram",
                               placeholder="Tất cả", format_func=lambda r: f"{r} GB")
    out = df
    if sources:
        out = out[out["source_name"].isin(sources)]
    if brands:
        out = out[out["brand"].isin(brands)]
    if cpus:
        out = out[out["cpu"].isin(cpus)]
    if rams:
        out = out[out["ram_gb"].isin(rams)]
    if with_price:
        lo, hi = int(df["price"].min() // 1e6), int(df["price"].max() // 1e6 + 1)
        pr = cols[4].slider("Giá (triệu ₫)", lo, hi, (lo, hi), key=f"{key}_price")
        out = out[out["price"].between(pr[0] * 1e6, pr[1] * 1e6)]
    return out


def product_label(row) -> str:
    return f"{row['name']} · {row['source_name']} · {vnd(row['price'])}"


def product_picker(df: pd.DataFrame, label: str, key: str, default_id: int | None = None) -> int | None:
    """Selectbox chọn 1 sản phẩm (có ô gõ để tìm)."""
    if df.empty:
        st.info("Chưa có sản phẩm nào.")
        return None
    df = df.sort_values("name")
    ids = df["id"].tolist()
    labels = dict(zip(ids, df.apply(product_label, axis=1)))
    index = ids.index(default_id) if default_id in ids else 0
    return st.selectbox(label, ids, index=index, format_func=lambda i: labels[i], key=key)


_money = lambda label: st.column_config.NumberColumn(label, format="localized", width=110)  # noqa: E731

PRODUCT_COLUMNS = {
    "id": None,
    "name": st.column_config.TextColumn("Sản phẩm", width=340, pinned=True),
    "source_name": st.column_config.TextColumn("Nơi bán", width=120),
    "brand": st.column_config.TextColumn("Hãng", width=70),
    "cpu": st.column_config.TextColumn("CPU", width=140),
    "ram_gb": st.column_config.NumberColumn("RAM", format="%d GB", width=70),
    "storage_gb": st.column_config.NumberColumn("SSD", format="%d GB", width=80),
    "model_code": st.column_config.TextColumn("Mã model", width=120),
    "price": _money("Giá (₫)"),
    "original_price": _money("Niêm yết (₫)"),
    "current_price": _money("Giá hiện tại (₫)"),
    "min_price": _money("Thấp nhất (₫)"),
    "max_price": _money("Cao nhất (₫)"),
    "discount_pct": st.column_config.NumberColumn("Giảm", format="%.0f%%", width=60),
    "change_pct": st.column_config.NumberColumn("Thay đổi", format="%+.1f%%", width=80),
    "history_signal": st.column_config.TextColumn("Tín hiệu", width=130),
    "market_signal": st.column_config.TextColumn("So với phân khúc", width=130),
    "segment": st.column_config.TextColumn("Phân khúc", width=190),
    "vs_segment_pct": st.column_config.NumberColumn("Lệch trung vị", format="%+.1f%%", width=100),
    "note": st.column_config.TextColumn("Ghi chú", width=140),
    "url": st.column_config.LinkColumn("Link", display_text="Mở", width=50),
}
