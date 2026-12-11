"""Giao diện dòng lệnh (CLI) của hệ thống theo dõi giá laptop.

Ví dụ:
    python main.py seed                 # nạp dữ liệu mẫu 120 ngày
    python main.py import-csv file.csv  # nhập dataset CSV
    python main.py collect              # thu thập từ các website trong config/sources.json
    python main.py stats                # thống kê CSDL
"""
from __future__ import annotations

import argparse
import logging
import sys

from laptop_tracker import analysis, config
from laptop_tracker import collector_service as svc
from laptop_tracker.charts import save_history_png
from laptop_tracker.collectors import write_sample_csv
from laptop_tracker.compare import compare_sources, price_matrix
from laptop_tracker.database import Database
from laptop_tracker.search import SearchQuery, find_product, search

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")


def cmd_seed(db: Database, args) -> None:
    print(svc.seed_sample(db, days=args.days))
    path = write_sample_csv(days=args.days)
    print(f"Đã ghi dataset mẫu ra {path}")


def cmd_import_csv(db: Database, args) -> None:
    print(svc.import_csv(db, args.path))


def cmd_collect(db: Database, args) -> None:
    results = svc.collect_websites(db, args.sources)
    if not results:
        print("Không có website nào đang bật trong config/sources.json")
    for r in results:
        print(r)


def cmd_stats(db: Database, args) -> None:
    for k, v in db.counts().items():
        print(f"{k:15s} {v:>8,}")


def money(v) -> str:
    return f"{v:,.0f}".replace(",", ".") if v == v else "-"  # v == v: không phải NaN


def show(df, columns: dict[str, str], money_cols=()) -> None:
    """In DataFrame ra màn hình với tên cột tiếng Việt."""
    if df.empty:
        print("(không có kết quả)")
        return
    out = df[list(columns)].copy()
    for c in money_cols:
        out[c] = out[c].map(money)
    print(out.rename(columns=columns).to_string(index=False))


def resolve_product(db: Database, text: str) -> int:
    pid = find_product(db, text)
    if pid is None:
        sys.exit(f"Không tìm thấy sản phẩm: {text}")
    return pid


def cmd_search(db: Database, args) -> None:
    res = search(db, SearchQuery(keyword=args.keyword or "", brand=args.brand,
                                 min_price=args.min_price, max_price=args.max_price,
                                 min_ram=args.ram, in_stock_only=args.in_stock, sort_by=args.sort))
    show(res, {"product": "Sản phẩm", "brand": "Hãng", "best_price": "Giá tốt nhất",
               "best_source": "Nơi bán", "max_price": "Giá cao nhất", "spread_pct": "Chênh %",
               "n_sources": "Số nguồn"}, money_cols=("best_price", "max_price"))


def cmd_compare(db: Database, args) -> None:
    if not args.product:
        m = price_matrix(db)
        print(m.apply(lambda col: col.map(lambda v: money(v) if isinstance(v, float) else v)).to_string())
        return
    pid = resolve_product(db, args.product)
    print(f"So sánh giá: {db.products().set_index('id').loc[pid, 'name']}\n")
    cmp = compare_sources(db, pid, days=args.days)
    cmp["source"] = [("* " if b else "  ") + s for s, b in zip(cmp["source"], cmp["is_best"])]
    show(cmp, {"source": "Nguồn", "current_price": "Giá hiện tại", "diff_vs_best": "Chênh",
               "diff_pct": "Chênh %", "in_stock": "Còn hàng", "min_price": f"Min {args.days}n",
               "max_price": f"Max {args.days}n"},
         money_cols=("current_price", "diff_vs_best", "min_price", "max_price"))
    print("\n* = nơi bán rẻ nhất (còn hàng)")


def cmd_analyze(db: Database, args) -> None:
    pid = resolve_product(db, args.product)
    st = analysis.product_stats(db, pid)
    print(f"Phân tích giá: {st.iloc[0]['product']}\n")
    show(st, {"source": "Nguồn", "current": "Hiện tại", "min": "Thấp nhất", "max": "Cao nhất",
              "mean": "Trung bình", "change_pct": "Thay đổi %", "volatility_pct": "Biến động %",
              "level": "Đánh giá"}, money_cols=("current", "min", "max", "mean"))
    an = analysis.detect_anomalies(db.history(product_id=pid)).tail(args.last)
    print(f"\nCác lần giá bất thường gần nhất ({len(an)}):")
    an = an.assign(date=an["collected_at"].dt.strftime("%d/%m/%Y"))
    show(an, {"date": "Ngày", "source": "Nguồn", "kind": "Loại", "price": "Giá",
              "baseline": "Mức thường", "pct_vs_base": "Lệch %"}, money_cols=("price", "baseline"))


def cmd_alerts(db: Database, args) -> None:
    al = analysis.current_alerts(db)
    if args.kind:
        al = al[al["kind"] == {"low": analysis.LOW, "high": analysis.HIGH}[args.kind]]
    show(al, {"kind": "Loại", "product": "Sản phẩm", "source": "Nguồn", "price": "Giá",
              "reason": "Lý do"}, money_cols=("price",))
    print("\nGần đáy lịch sử nhất:")
    show(analysis.best_deals(db, top=5), {"product": "Sản phẩm", "source": "Nguồn", "current": "Hiện tại",
                                          "min": "Thấp nhất", "position_pct": "Vị trí %"},
         money_cols=("current", "min"))


def cmd_watch(db: Database, args) -> None:
    print(f"Thu thập định kỳ mỗi {args.every} phút. Nhấn Ctrl+C để dừng.")
    svc.run_periodically(db, args.every, times=args.times, sources_file=args.sources)


def cmd_chart(db: Database, args) -> None:
    pid = resolve_product(db, args.product)
    hist = db.history(product_id=pid)
    name = hist.iloc[0]["product"]
    out = args.out or config.EXPORT_DIR / f"bieu_do_{pid}.png"
    print(f"Đã lưu biểu đồ: {save_history_png(hist, out, f'Biến động giá: {name}')}")


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Hệ thống theo dõi và phân tích giá laptop")
    p.add_argument("--db", default=None, help=f"đường dẫn CSDL (mặc định {config.DB_PATH})")
    p.add_argument("-v", "--verbose", action="store_true")
    sub = p.add_subparsers(dest="command", required=True)

    s = sub.add_parser("seed", help="nạp dữ liệu mẫu (giả lập)")
    s.add_argument("--days", type=int, default=120)
    s.set_defaults(func=cmd_seed)

    s = sub.add_parser("import-csv", help="nhập giá từ file CSV")
    s.add_argument("path")
    s.set_defaults(func=cmd_import_csv)

    s = sub.add_parser("collect", help="thu thập giá từ website")
    s.add_argument("--sources", default=None, help="file cấu hình website")
    s.set_defaults(func=cmd_collect)

    s = sub.add_parser("watch", help="thu thập website định kỳ theo thời gian")
    s.add_argument("--every", type=float, default=config.DEFAULT_INTERVAL_MINUTES, help="số phút giữa 2 lần")
    s.add_argument("--times", type=int, default=None, help="số lần chạy (mặc định: chạy mãi)")
    s.add_argument("--sources", default=None)
    s.set_defaults(func=cmd_watch)

    s = sub.add_parser("stats", help="thống kê số bản ghi")
    s.set_defaults(func=cmd_stats)

    s = sub.add_parser("search", help="tìm kiếm sản phẩm")
    s.add_argument("keyword", nargs="?", help="từ khoá: tên, hãng, CPU")
    s.add_argument("--brand")
    s.add_argument("--min-price", type=float)
    s.add_argument("--max-price", type=float)
    s.add_argument("--ram", type=int, help="RAM tối thiểu (GB)")
    s.add_argument("--in-stock", action="store_true", help="chỉ sản phẩm còn hàng")
    s.add_argument("--sort", choices=["best_price", "name", "saving"], default="best_price")
    s.set_defaults(func=cmd_search)

    s = sub.add_parser("compare", help="so sánh giá giữa các nguồn")
    s.add_argument("product", nargs="?", help="tên/từ khoá sản phẩm; bỏ trống = bảng tất cả")
    s.add_argument("--days", type=int, default=30)
    s.set_defaults(func=cmd_compare)

    s = sub.add_parser("analyze", help="thống kê và lịch sử giá bất thường của 1 sản phẩm")
    s.add_argument("product")
    s.add_argument("--last", type=int, default=10, help="số lần bất thường gần nhất cần in")
    s.set_defaults(func=cmd_analyze)

    s = sub.add_parser("alerts", help="cảnh báo giá cao / thấp hiện tại")
    s.add_argument("--kind", choices=["low", "high"])
    s.set_defaults(func=cmd_alerts)

    s = sub.add_parser("chart", help="xuất biểu đồ biến động giá ra file PNG")
    s.add_argument("product")
    s.add_argument("-o", "--out", help="đường dẫn file PNG")
    s.set_defaults(func=cmd_chart)
    return p


def main(argv: list[str] | None = None) -> None:
    args = build_parser().parse_args(argv)
    logging.basicConfig(level=logging.INFO if args.verbose else logging.WARNING,
                        format="%(asctime)s [%(levelname)s] %(message)s")
    config.ensure_dirs()
    with Database(args.db) as db:
        args.func(db, args)


if __name__ == "__main__":
    main()
