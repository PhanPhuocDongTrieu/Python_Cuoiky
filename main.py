"""Giao diện dòng lệnh (CLI) của hệ thống theo dõi giá laptop.

Thu thập & dữ liệu:
    python main.py collect                          # FPT Shop, TGDĐ, Tiki + các website trong config/sources.json
    python main.py collect --sources tiki -k "laptop asus" -n 20
    python main.py collect --every 360              # lặp mỗi 6 giờ (giữ cửa sổ mở)
    python main.py web                              # chỉ các website cấu hình bằng CSS selector
    python main.py import-csv data/sample/laptop_prices_sample.csv --origin simulated
    python main.py export-csv data/laptop_price_history_real.csv
    python main.py simulate --days 45               # sinh lịch sử mô phỏng để demo biểu đồ

Tra cứu & phân tích:
    python main.py stats
    python main.py search "vivobook" --max-price 20000000 --ram 16
    python main.py compare                          # các model bán ở >= 2 nơi
    python main.py compare "83UQ003NVN"             # 1 sản phẩm: giá ở các nơi bán
    python main.py analyze "macbook air m4"         # thống kê + các lần giá bất thường
    python main.py alerts --kind low
    python main.py chart "macbook air m4" -o bieu_do.png
"""
from __future__ import annotations

import argparse
import sys
import time
from datetime import datetime

import pandas as pd

from src import analysis, config, db
from src.charts import save_history_png
from src.collectors import COLLECTORS
from src.importers import export_history_csv, import_price_csv, load_web_sources, run_web_collection
from src.pipeline import run_collection
from src.processing import strip_accents
from src.simulate import simulate_history

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")


# ------------------------------------------------------------------ tiện ích in bảng
def money(v) -> str:
    return "-" if pd.isna(v) else f"{v:,.0f}".replace(",", ".")


def show(df: pd.DataFrame, columns: dict[str, str], money_cols=(), limit: int | None = None) -> None:
    if df.empty:
        print("(không có kết quả)")
        return
    out = df[list(columns)].head(limit).copy() if limit else df[list(columns)].copy()
    for c in money_cols:
        out[c] = out[c].map(money)
    for c in out.columns:
        if out[c].dtype == float:
            out[c] = out[c].map(lambda v: "-" if pd.isna(v) else f"{v:g}")
        elif out[c].dtype == object:
            out[c] = out[c].fillna("-").astype(str).str.slice(0, 60)
    print(out.rename(columns=columns).to_string(index=False))


def load(include_simulated: bool = True):
    latest = db.load_latest()
    history = db.load_history(include_simulated)
    return latest, history, analysis.build_overview(latest, history)


def text_mask(series: pd.Series, text: str) -> pd.Series:
    """Tìm không phân biệt hoa thường / dấu, mọi từ phải xuất hiện."""
    norm = series.fillna("").map(lambda s: strip_accents(s).lower())
    mask = pd.Series(True, index=series.index)
    for word in strip_accents(text).lower().split():
        mask &= norm.str.contains(word, regex=False)
    return mask


def resolve_product(overview: pd.DataFrame, text: str) -> pd.Series:
    if text.isdigit() and (overview["id"] == int(text)).any():
        return overview[overview["id"] == int(text)].iloc[0]
    hits = overview[text_mask(overview["name"] + " " + overview["model_code"].fillna(""), text)]
    if hits.empty:
        sys.exit(f"Không tìm thấy sản phẩm: {text}")
    if len(hits) > 1:
        print(f"({len(hits)} sản phẩm khớp, lấy sản phẩm rẻ nhất; dùng ID để chọn chính xác)\n")
    return hits.sort_values("price").iloc[0]


# ------------------------------------------------------------------ thu thập & dữ liệu
def cmd_collect(args) -> None:
    keywords = [(k, args.max_items) for k in args.keyword] if args.keyword else None
    while True:
        print(f"[{datetime.now():%Y-%m-%d %H:%M:%S}] Bắt đầu thu thập...")
        r = run_collection(keywords, args.sources, progress=lambda p, msg: print(f"  {p:5.0%}  {msg}"))
        if not args.no_web and load_web_sources():
            w = run_web_collection()
            r = {k: r[k] + w[k] for k in r}
        print(f"  => {r['found']} laptop hợp lệ, {r['saved']} điểm giá mới")
        for err in r["errors"]:
            print("  [LỖI]", err)
        if args.every <= 0:
            break
        time.sleep(args.every * 60)


def cmd_web(args) -> None:
    sites = load_web_sources(args.config)
    if not sites:
        print("Không có website nào đang bật trong", args.config or config.WEB_SOURCES_FILE)
        return
    r = run_web_collection(args.config)
    print(f"{len(sites)} website · {r['found']} laptop hợp lệ · {r['saved']} điểm giá mới")
    for err in r["errors"]:
        print("  [LỖI]", err)


def cmd_import(args) -> None:
    r = import_price_csv(args.path, origin=args.origin)
    print(f"Đọc {r['rows']} dòng · {r['products']} sản phẩm · {r['inserted']} điểm giá mới")


def cmd_export(args) -> None:
    n = export_history_csv(args.path, include_simulated=args.with_simulated)
    print(f"Đã xuất {n} điểm giá ra {args.path}")


def cmd_simulate(args) -> None:
    n, products = simulate_history(args.days, args.seed)
    print(f"Đã tạo {n} điểm giá mô phỏng cho {products} sản phẩm ({args.days} ngày).")


# ------------------------------------------------------------------ tra cứu & phân tích
def cmd_stats(args) -> None:
    row = db.query_df(
        "SELECT (SELECT COUNT(*) FROM products) AS products, (SELECT COUNT(*) FROM sources) AS sources, "
        "(SELECT COUNT(*) FROM price_history) AS prices, "
        "(SELECT COUNT(*) FROM price_history WHERE origin = 'simulated') AS simulated, "
        "(SELECT MAX(collected_at) FROM price_history WHERE origin != 'simulated') AS last_update").iloc[0]
    print(f"Sản phẩm        {row.products:>8,}\nNguồn           {row.sources:>8,}\n"
          f"Điểm giá        {row.prices:>8,}  (mô phỏng: {row.simulated:,})\nCập nhật        {row.last_update}")
    by_src = db.query_df("SELECT s.name AS source, COUNT(p.id) AS n FROM sources s "
                         "LEFT JOIN products p ON p.source_id = s.id GROUP BY s.id ORDER BY n DESC")
    print()
    show(by_src, {"source": "Nguồn", "n": "Sản phẩm"})


def cmd_search(args) -> None:
    _, _, ov = load()
    m = text_mask(ov["name"] + " " + ov["cpu"].fillna("") + " " + ov["model_code"].fillna(""),
                  args.keyword or "")
    if args.brand:
        m &= ov["brand"].str.lower() == args.brand.lower()
    if args.source:
        m &= text_mask(ov["source_name"] + " " + ov["source_code"], args.source)
    if args.min_price:
        m &= ov["price"] >= args.min_price
    if args.max_price:
        m &= ov["price"] <= args.max_price
    if args.ram:
        m &= ov["ram_gb"] >= args.ram
    res = ov[m].sort_values(args.sort, ascending=args.sort != "discount_pct")
    print(f"{len(res)} kết quả\n")
    show(res, {"id": "ID", "name": "Sản phẩm", "source_name": "Nơi bán", "price": "Giá",
               "discount_pct": "Giảm %", "history_signal": "Tín hiệu"}, money_cols=("price",), limit=args.limit)


def cmd_compare(args) -> None:
    latest, _, ov = load()
    if not args.product:
        m = analysis.cross_source_matches(latest)
        if m.empty:
            print("Chưa có model nào bán ở từ 2 nơi trở lên.")
            return
        srcs = [c for c in m.columns if c not in {"model_code", "name", "chenh_lech", "chenh_lech_pct", "re_nhat_tai"}]
        show(m, {"model_code": "Mã model", **{s: s for s in srcs}, "chenh_lech_pct": "Chênh %",
                 "re_nhat_tai": "Rẻ nhất tại"}, money_cols=srcs, limit=args.limit)
        return
    p = resolve_product(ov, args.product)
    print(f"So sánh giá: {p['name']}  [{p['source_name']}]\n")
    rows = pd.concat([latest[latest["id"] == p["id"]],
                      analysis.find_similar(latest, int(p["id"]), top=10, min_score=0.75)])
    rows = rows.sort_values("price")
    rows["diff"] = rows["price"] - rows["price"].min()
    show(rows, {"source_name": "Nơi bán", "name": "Sản phẩm", "price": "Giá", "diff": "Hơn rẻ nhất"},
         money_cols=("price", "diff"))


def cmd_analyze(args) -> None:
    _, history, ov = load(not args.real_only)
    p = resolve_product(ov, args.product)
    h = history[history["product_id"] == p["id"]]
    print(f"Phân tích giá: {p['name']}  [{p['source_name']}]\n")
    print(f"  Hiện tại   {money(p['price'])}  ({analysis.price_level(p['price'], h['price'].min(), h['price'].max())})")
    print(f"  Thấp nhất  {money(h['price'].min())}\n  Cao nhất   {money(h['price'].max())}")
    print(f"  Trung bình {money(round(h['price'].mean(), -3))}  · {len(h)} lần ghi nhận")
    print(f"  Tín hiệu   {p['history_signal']} · {p['market_signal']} ({p['segment']})")
    an = analysis.detect_anomalies(h).tail(args.last)
    print(f"\nCác lần giá bất thường gần nhất ({len(an)}):")
    an = an.assign(date=an["collected_at"].dt.strftime("%d/%m/%Y"))
    show(an, {"date": "Ngày", "kind": "Loại", "price": "Giá", "baseline": "Mức thường", "pct_vs_base": "Lệch %"},
         money_cols=("price", "baseline"))


def cmd_alerts(args) -> None:
    _, _, ov = load()
    groups = {"low": analysis.GOOD_SIGNALS, "high": analysis.BAD_SIGNALS}
    kinds = groups[args.kind] if args.kind else analysis.GOOD_SIGNALS | analysis.BAD_SIGNALS
    res = ov[ov["history_signal"].isin(kinds) | ov["market_signal"].isin(kinds)]
    print(f"{len(res)} sản phẩm có tín hiệu giá đáng chú ý\n")
    show(res.sort_values("change_pct"), {"id": "ID", "name": "Sản phẩm", "source_name": "Nơi bán",
                                         "price": "Giá", "change_pct": "Đổi %", "history_signal": "Lịch sử",
                                         "market_signal": "Thị trường"}, money_cols=("price",), limit=args.limit)
    targets = db.load_alerts()
    hit = targets[targets["current_price"] <= targets["target_price"]]
    if not hit.empty:
        print("\nĐã chạm giá mong muốn:")
        show(hit, {"name": "Sản phẩm", "current_price": "Giá hiện tại", "target_price": "Giá mong muốn"},
             money_cols=("current_price", "target_price"))


def cmd_chart(args) -> None:
    _, history, ov = load()
    p = resolve_product(ov, args.product)
    h = history[history["product_id"] == p["id"]]
    out = args.out or config.EXPORT_DIR / f"bieu_do_{p['id']}.png"
    print("Đã lưu biểu đồ:", save_history_png(h, out, f"{p['name']} · {p['source_name']}"))


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Hệ thống theo dõi và phân tích giá laptop")
    sub = p.add_subparsers(dest="command", required=True)

    s = sub.add_parser("collect", help="thu thập giá từ FPT Shop, TGDĐ, Tiki (+ website cấu hình)")
    s.add_argument("-k", "--keyword", action="append", help="từ khóa (lặp lại được); mặc định: từ khóa trong CSDL")
    s.add_argument("-n", "--max-items", type=int, default=40, help="số kết quả tối đa mỗi từ khóa")
    s.add_argument("--sources", nargs="+", choices=list(COLLECTORS), help="chỉ thu thập các nguồn này")
    s.add_argument("--no-web", action="store_true", help="bỏ qua các website trong config/sources.json")
    s.add_argument("--every", type=float, default=0, help="lặp lại sau N phút (0 = chạy 1 lần)")
    s.set_defaults(func=cmd_collect)

    s = sub.add_parser("web", help="thu thập các website cấu hình bằng CSS selector")
    s.add_argument("--config", default=None, help=f"file cấu hình (mặc định {config.WEB_SOURCES_FILE.name})")
    s.set_defaults(func=cmd_web)

    s = sub.add_parser("import-csv", help="nhập dataset lịch sử giá từ CSV")
    s.add_argument("path")
    s.add_argument("--origin", default="dataset", choices=["dataset", "crawl", "simulated"],
                   help="đánh dấu nguồn gốc dữ liệu (simulated = dữ liệu giả lập, có thể ẩn/xóa)")
    s.set_defaults(func=cmd_import)

    s = sub.add_parser("export-csv", help="xuất lịch sử giá ra CSV (nhập lại được)")
    s.add_argument("path", nargs="?", default=str(config.REAL_DATASET))
    s.add_argument("--with-simulated", action="store_true")
    s.set_defaults(func=cmd_export)

    s = sub.add_parser("simulate", help="sinh lịch sử giá mô phỏng để demo biểu đồ")
    s.add_argument("--days", type=int, default=45)
    s.add_argument("--seed", type=int, default=42)
    s.set_defaults(func=cmd_simulate)

    sub.add_parser("stats", help="thống kê CSDL").set_defaults(func=cmd_stats)

    s = sub.add_parser("search", help="tìm kiếm sản phẩm")
    s.add_argument("keyword", nargs="?", help="tên, CPU hoặc mã model")
    s.add_argument("--brand")
    s.add_argument("--source", help="nơi bán, VD: fpt, tgdd, tiki")
    s.add_argument("--min-price", type=float)
    s.add_argument("--max-price", type=float)
    s.add_argument("--ram", type=int, help="RAM tối thiểu (GB)")
    s.add_argument("--sort", choices=["price", "discount_pct", "change_pct"], default="price")
    s.add_argument("--limit", type=int, default=30)
    s.set_defaults(func=cmd_search)

    s = sub.add_parser("compare", help="so sánh giá giữa các nơi bán")
    s.add_argument("product", nargs="?", help="ID / tên / mã model; bỏ trống = mọi model bán ở >= 2 nơi")
    s.add_argument("--limit", type=int, default=30)
    s.set_defaults(func=cmd_compare)

    s = sub.add_parser("analyze", help="thống kê và các lần giá bất thường của 1 sản phẩm")
    s.add_argument("product")
    s.add_argument("--last", type=int, default=10)
    s.add_argument("--real-only", action="store_true", help="bỏ dữ liệu mô phỏng")
    s.set_defaults(func=cmd_analyze)

    s = sub.add_parser("alerts", help="sản phẩm có giá thấp / cao bất thường")
    s.add_argument("--kind", choices=["low", "high"])
    s.add_argument("--limit", type=int, default=30)
    s.set_defaults(func=cmd_alerts)

    s = sub.add_parser("chart", help="xuất biểu đồ biến động giá ra PNG (Matplotlib)")
    s.add_argument("product")
    s.add_argument("-o", "--out")
    s.set_defaults(func=cmd_chart)
    return p


def main(argv: list[str] | None = None) -> None:
    args = build_parser().parse_args(argv)
    db.init_db()
    args.func(args)


if __name__ == "__main__":
    main()
