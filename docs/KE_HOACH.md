# Kế hoạch & Checkpoint — Hệ thống theo dõi giá Laptop

**Đề tài 3:** Hệ thống theo dõi và phân tích giá sản phẩm (áp dụng cho laptop).

**Yêu cầu đề bài:** Thu thập giá một nhóm sản phẩm từ website, API hoặc dataset theo thời gian.
Kết quả cần đạt: lưu lịch sử giá; tìm kiếm sản phẩm; so sánh giá giữa các nguồn;
biểu đồ biến động giá; phát hiện giá cao/thấp; dashboard theo dõi.

Mỗi checkpoint là **một commit + một git tag** (`cp1` … `cp7`).
Xem lại code tại một checkpoint: `git checkout cp3`. Quay về bản mới nhất: `git checkout main`.

| CP | Nội dung | Yêu cầu đề bài đáp ứng | File chính | Kiểm tra |
|----|----------|------------------------|------------|----------|
| cp1 | Khung dự án, cấu hình, kế hoạch | — | `laptop_tracker/config.py`, `requirements.txt` | `python -c "import laptop_tracker"` |
| cp2 | Cơ sở dữ liệu SQLite: sản phẩm, nguồn, lịch sử giá | Lưu lịch sử giá | `laptop_tracker/database.py` | `pytest tests/test_database.py` |
| cp3 | Thu thập giá: dataset CSV, website (HTML scraper), dữ liệu mẫu | Thu thập từ website / dataset theo thời gian | `laptop_tracker/collectors/`, `laptop_tracker/collector_service.py` | `python main.py seed` |
| cp4 | Tìm kiếm sản phẩm + so sánh giá giữa các nguồn | Tìm kiếm; So sánh giá giữa các nguồn | `laptop_tracker/search.py`, `laptop_tracker/compare.py` | `python main.py search "dell"` |
| cp5 | Phân tích thống kê, phát hiện giá cao/thấp bất thường | Phát hiện giá cao/thấp | `laptop_tracker/analysis.py` | `python main.py alerts` |
| cp6 | Biểu đồ biến động giá + Dashboard Streamlit | Biểu đồ; Dashboard theo dõi | `laptop_tracker/charts.py`, `app.py` | `streamlit run app.py` |
| cp7 | CLI hoàn chỉnh, thu thập định kỳ, test, tài liệu | Theo thời gian (định kỳ) | `main.py`, `tests/`, `README.md` | `pytest` |

## Trạng thái

- [x] cp1 — Khung dự án
- [x] cp2 — Database
- [x] cp3 — Thu thập dữ liệu
- [x] cp4 — Tìm kiếm & so sánh
- [x] cp5 — Phân tích & phát hiện giá cao/thấp
- [x] cp6 — Biểu đồ & dashboard
- [x] cp7 — CLI, test, tài liệu

## Thiết kế dữ liệu

```
products (id, name, brand, cpu, ram_gb, storage_gb, screen_inch)
sources  (id, name, kind, base_url)                 -- kind: website | dataset | sample
listings (id, product_id, source_id, url)           -- 1 sản phẩm bán ở 1 nguồn
price_history (id, listing_id, price, in_stock, collected_at)
```

## Luồng xử lý

```
Nguồn (CSV / Website / Mẫu) --> Collector --> PriceRecord --> collector_service --> SQLite
                                                                                  |
              Dashboard / CLI <-- charts <-- analysis / compare / search <--------+
```
