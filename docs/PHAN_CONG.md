# Phân công nhiệm vụ

> Điền tên thành viên. Mỗi người nên hiểu & giải thích được phần mình phụ trách và luồng tổng thể.

| Thành viên | MSSV | Phụ trách | File chính |
|---|---|---|---|
| ……… | ……… | Thu thập dữ liệu (API FPT Shop, Tiki; Web Scraping TGDĐ), lập lịch thu thập | `src/collectors.py`, `src/importers.py`, `src/pipeline.py`, `main.py` |
| ……… | ……… | Làm sạch & xử lý dữ liệu (pandas, regex), unit test | `src/processing.py`, `tests/` |
| ……… | ……… | Thiết kế CSDL, CRUD, trang Quản lý dữ liệu | `schema.sql`, `src/db.py`, `views/manage.py` |
| ……… | ……… | Phân tích & phát hiện bất thường, trang So sánh / Cảnh báo | `src/analysis.py`, `views/compare.py`, `views/alerts.py` |
| ……… | ……… | Dashboard & trực quan hóa, báo cáo, slide, demo | `app.py`, `views/dashboard.py`, `views/products.py`, `src/charts.py`, `docs/` |
