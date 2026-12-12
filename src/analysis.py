"""Phân tích dữ liệu giá: thống kê theo sản phẩm, phát hiện giá cao/thấp, so sánh nguồn."""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import config
from .processing import similarity

# Nhãn tín hiệu giá (giao diện tự tô màu theo nhóm GOOD/BAD)
NORMAL = "Bình thường"
NO_DATA = "Chưa đủ dữ liệu"
LOWEST = "Thấp nhất lịch sử"
HIGHEST = "Cao nhất lịch sử"
BIG_DROP = "Vừa giảm mạnh"
UNUSUAL_LOW = "Thấp bất thường"
UNUSUAL_HIGH = "Cao bất thường"
CHEAP_VS_MARKET = "Rẻ hơn phân khúc"
PRICEY_VS_MARKET = "Đắt hơn phân khúc"
FEW_SAMPLES = "Phân khúc ít mẫu"
GOOD_SIGNALS = {LOWEST, BIG_DROP, UNUSUAL_LOW, CHEAP_VS_MARKET}
BAD_SIGNALS = {HIGHEST, UNUSUAL_HIGH, PRICEY_VS_MARKET}


def product_stats(history: pd.DataFrame) -> pd.DataFrame:
    """Thống kê lịch sử giá của từng sản phẩm: hiện tại, trước đó, min, max, TB, độ lệch chuẩn."""
    if history.empty:
        return pd.DataFrame()
    h = history.sort_values(["product_id", "collected_at", "record_id"])
    g = h.groupby("product_id")["price"]
    stats = pd.DataFrame({
        "current_price": g.last(),
        "prev_price": g.apply(lambda s: s.iloc[-2] if len(s) > 1 else np.nan),
        "min_price": g.min(),
        "max_price": g.max(),
        "mean_price": g.mean().round(0),
        "std_price": g.std(ddof=0).fillna(0),
        "n_points": g.size(),
        "first_date": h.groupby("product_id")["collected_at"].min(),
        "last_date": h.groupby("product_id")["collected_at"].max(),
    })
    stats["change"] = stats["current_price"] - stats["prev_price"]
    stats["change_pct"] = (stats["change"] / stats["prev_price"] * 100).round(2)
    stats["vs_mean_pct"] = ((stats["current_price"] / stats["mean_price"] - 1) * 100).round(2)
    with np.errstate(divide="ignore", invalid="ignore"):
        z = (stats["current_price"] - stats["mean_price"]) / stats["std_price"]
    stats["zscore"] = z.replace([np.inf, -np.inf], np.nan).fillna(0).round(2)
    return stats.reset_index()


def history_signal(row) -> str:
    """Tín hiệu dựa trên lịch sử giá của chính sản phẩm."""
    if row.n_points < 2 or row.max_price == row.min_price:
        return NO_DATA
    if row.current_price <= row.min_price:
        return LOWEST
    if row.current_price >= row.max_price:
        return HIGHEST
    if row.change_pct <= config.DROP_ALERT_PCT:
        return BIG_DROP
    if row.zscore <= -config.ZSCORE_THRESHOLD:
        return UNUSUAL_LOW
    if row.zscore >= config.ZSCORE_THRESHOLD:
        return UNUSUAL_HIGH
    return NORMAL


def market_outliers(latest: pd.DataFrame) -> pd.DataFrame:
    """So với thị trường: trong cùng phân khúc (CPU + RAM), giá nằm ngoài khoảng IQR là bất thường."""
    if latest.empty:
        return latest.assign(segment_median=np.nan, vs_segment_pct=np.nan, market_signal="")
    df = latest.copy()
    ram = df["ram_gb"].map(lambda r: f"RAM {int(r)}GB" if pd.notna(r) else "RAM chưa rõ")
    df["segment"] = df["cpu"].fillna("Khác") + " · " + ram
    grp = df.groupby("segment")["price"]
    q1, q3 = grp.transform(lambda s: s.quantile(0.25)), grp.transform(lambda s: s.quantile(0.75))
    iqr = q3 - q1
    df["segment_median"] = grp.transform("median")
    df["segment_size"] = grp.transform("size")
    df["vs_segment_pct"] = ((df["price"] / df["segment_median"] - 1) * 100).round(1)
    df["market_signal"] = NORMAL
    enough = df["segment_size"] >= 5
    df.loc[enough & (df["price"] < q1 - 1.5 * iqr), "market_signal"] = CHEAP_VS_MARKET
    df.loc[enough & (df["price"] > q3 + 1.5 * iqr), "market_signal"] = PRICEY_VS_MARKET
    df.loc[~enough, "market_signal"] = FEW_SAMPLES
    return df


def build_overview(latest: pd.DataFrame, history: pd.DataFrame) -> pd.DataFrame:
    """Bảng tổng hợp: giá mới nhất + thống kê lịch sử + tín hiệu."""
    if latest.empty:
        return latest
    stats = product_stats(history)
    df = latest.merge(stats, left_on="id", right_on="product_id", how="left")
    df["history_signal"] = df.apply(history_signal, axis=1) if not stats.empty else NO_DATA
    df = market_outliers(df)
    return df


def daily_series(history: pd.DataFrame, product_ids: list[int]) -> pd.DataFrame:
    """Chuỗi giá theo ngày (lấy giá cuối ngày, điền tiếp ngày thiếu) cho các sản phẩm được chọn."""
    h = history[history["product_id"].isin(product_ids)].copy()
    if h.empty:
        return h
    h["date"] = h["collected_at"].dt.normalize()
    daily = (h.sort_values("collected_at")
               .groupby(["product_id", "date"])["price"].last()
               .unstack("product_id"))
    full_index = pd.date_range(daily.index.min(), daily.index.max(), freq="D")
    daily = daily.reindex(full_index).ffill()
    daily.index.name = "date"
    return daily.reset_index().melt(id_vars="date", var_name="product_id", value_name="price").dropna()


def source_summary(latest: pd.DataFrame) -> pd.DataFrame:
    if latest.empty:
        return latest
    return (latest.groupby("source_name")
            .agg(so_san_pham=("id", "count"),
                 gia_tb=("price", "mean"),
                 gia_trung_vi=("price", "median"),
                 gia_thap_nhat=("price", "min"),
                 gia_cao_nhat=("price", "max"),
                 giam_gia_tb_pct=("discount_pct", lambda s: s.fillna(0).mean()))
            .round(1).reset_index())


def cross_source_matches(latest: pd.DataFrame) -> pd.DataFrame:
    """Ghép cùng một model ở nhiều nguồn dựa trên mã model trích từ tên."""
    df = latest.dropna(subset=["model_code"])
    multi = df.groupby("model_code")["source_code"].nunique()
    codes = multi[multi >= 2].index
    if len(codes) == 0:
        return pd.DataFrame()
    m = df[df["model_code"].isin(codes)]
    pivot = m.pivot_table(index="model_code", columns="source_name", values="price", aggfunc="min")
    pivot["chenh_lech"] = pivot.max(axis=1) - pivot.min(axis=1)
    pivot["chenh_lech_pct"] = (pivot["chenh_lech"] / pivot.drop(columns="chenh_lech").min(axis=1) * 100).round(1)
    pivot["re_nhat_tai"] = pivot.drop(columns=["chenh_lech", "chenh_lech_pct"]).idxmin(axis=1)
    names = m.groupby("model_code")["name"].first()
    return pivot.join(names).reset_index().sort_values("chenh_lech_pct", ascending=False)


def find_similar(latest: pd.DataFrame, product_id: int, top: int = 5, min_score: float = 0.5) -> pd.DataFrame:
    """Tìm sản phẩm tương tự ở NGUỒN KHÁC bằng độ giống tên (difflib)."""
    base = latest[latest["id"] == product_id]
    if base.empty:
        return pd.DataFrame()
    base = base.iloc[0]
    others = latest[latest["source_code"] != base["source_code"]].copy()
    if base.get("brand"):
        others = others[others["brand"] == base["brand"]]
    if others.empty:
        return others.assign(similarity=[], chenh_lech=[])
    others["similarity"] = others["name"].map(lambda n: round(similarity(base["name"], n), 3))
    if base.get("model_code"):
        others.loc[others["model_code"] == base["model_code"], "similarity"] = 1.0
    others = others[others["similarity"] >= min_score]
    others["chenh_lech"] = others["price"] - base["price"]
    return others.sort_values("similarity", ascending=False).head(top)


def price_index(daily: pd.DataFrame, group_col: str | None = None, start=None) -> pd.DataFrame:
    """Chỉ số giá nối chuỗi (chain-linked, kiểu Jevons như CPI).

    daily: cột date, product_id, price (+ group_col). Mỗi ngày lấy TRUNG BÌNH NHÂN của tỷ lệ
    giá hôm nay / hôm qua của các sản phẩm có giá ở cả 2 ngày, rồi nhân dồn -> chỉ số (ngày đầu = 100).
    Sản phẩm mới xuất hiện giữa chừng không làm chỉ số "nhảy" như khi so trung vị trực tiếp.
    """
    if daily.empty:
        return pd.DataFrame(columns=["date", "group", "index"])
    d = daily if start is None else daily[daily["date"] >= start]
    d = d.assign(group=d[group_col] if group_col else "Tất cả").sort_values(["product_id", "date"])
    d["log_ratio"] = np.log(d["price"] / d.groupby("product_id")["price"].shift())
    steps = d.dropna(subset=["log_ratio"]).groupby(["group", "date"])["log_ratio"].mean()
    out = []
    for g, s in steps.groupby(level=0):
        s = s.droplevel(0)
        first_day = d.loc[d["group"] == g, "date"].min()
        idx = pd.concat([pd.Series([0.0], index=[first_day]), s]).sort_index().cumsum()
        out.append(pd.DataFrame({"date": idx.index, "group": g, "index": 100 * np.exp(idx.values)}))
    return pd.concat(out, ignore_index=True) if out else pd.DataFrame(columns=["date", "group", "index"])


# ---------------------------------------------------------------- điểm bất thường theo thời gian
LOW_POINT, HIGH_POINT = "Giá thấp bất thường", "Giá cao bất thường"


def add_baseline(history: pd.DataFrame, window: int = config.BASELINE_WINDOW) -> pd.DataFrame:
    """Thêm cho mỗi điểm giá các cột chỉ dựa trên các điểm TRƯỚC nó (của cùng sản phẩm):

    - baseline:    trung vị `window` điểm trước — "mức giá thường"; dùng trung vị để vài ngày
                   khuyến mãi không kéo lệch mốc, tránh báo nhầm "giá cao" khi hết khuyến mãi
    - pct_vs_base: % chênh lệch so với baseline
    - zscore:      số độ lệch chuẩn so với baseline
    """
    if history.empty:
        return history.assign(baseline=[], pct_vs_base=[], zscore=[])
    h = history.sort_values(["product_id", "collected_at"]).copy()
    prev = h.groupby("product_id")["price"].shift(1)
    grp = prev.groupby(h["product_id"])
    h["baseline"] = grp.transform(lambda s: s.rolling(window, min_periods=3).median())
    sd = grp.transform(lambda s: s.rolling(window, min_periods=window // 2).std())
    h["pct_vs_base"] = ((h["price"] - h["baseline"]) / h["baseline"] * 100).round(2)
    h["zscore"] = ((h["price"] - h["baseline"]) / sd.replace(0, np.nan)).round(2)
    return h


def detect_anomalies(history: pd.DataFrame, dev_pct: float = config.BASELINE_DEV_PCT,
                     z_thr: float = config.ZSCORE_THRESHOLD) -> pd.DataFrame:
    """Mọi điểm giá lệch mạnh so với mức thường (dùng để đánh dấu trên biểu đồ / in ở CLI).

    Bất thường khi lệch >= dev_pct, hoặc |z| >= z_thr và lệch >= dev_pct / 2.
    """
    h = add_baseline(history)
    if h.empty:
        return h.assign(kind=[])
    pct, z = h["pct_vs_base"], h["zscore"]
    low = (pct <= -dev_pct) | ((z <= -z_thr) & (pct <= -dev_pct / 2))
    high = (pct >= dev_pct) | ((z >= z_thr) & (pct >= dev_pct / 2))
    h["kind"] = np.where(low, LOW_POINT, np.where(high, HIGH_POINT, ""))
    return h[h["kind"] != ""].reset_index(drop=True)


def price_level(current: float, low: float, high: float) -> str:
    """Vị trí giá hiện tại trong khoảng [thấp nhất, cao nhất] đã ghi nhận."""
    if high <= low:
        return "Ổn định"
    pos = (current - low) / (high - low)
    return "Giá tốt" if pos <= 0.25 else "Giá cao" if pos >= 0.75 else "Bình thường"
