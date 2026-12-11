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

from laptop_tracker import collector_service as svc
from laptop_tracker import config
from laptop_tracker.collectors import write_sample_csv
from laptop_tracker.database import Database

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

    s = sub.add_parser("stats", help="thống kê số bản ghi")
    s.set_defaults(func=cmd_stats)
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
