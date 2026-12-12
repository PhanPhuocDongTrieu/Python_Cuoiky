# BÁO CÁO ĐỒ ÁN – HỆ THỐNG THEO DÕI VÀ PHÂN TÍCH GIÁ LAPTOP

**Môn:** Lập trình Python (2511COMP180401) · **Nhóm:** ……… · **Ngày:** ……/12/2026

## 1. Bài toán

Giá laptop tại Việt Nam thay đổi liên tục theo chương trình khuyến mãi và khác nhau giữa các nhà bán lẻ.
Người mua khó biết: *giá hiện tại có đang tốt không? Mua ở đâu rẻ nhất? Nên chờ thêm không?*

**Mục tiêu:** xây dựng ứng dụng tự động thu thập giá laptop từ nhiều website theo thời gian, lưu lịch sử,
cho phép tìm kiếm, so sánh giá giữa các nguồn, vẽ biểu đồ biến động, phát hiện giá cao/thấp bất thường
và hiển thị trên một dashboard theo dõi.

## 2. Dữ liệu

| Nguồn | Phương pháp | Dữ liệu lấy được |
|---|---|---|
| FPT Shop | API JSON công khai (POST) | tên, hãng, giá bán, giá niêm yết, link, ảnh |
| Thế Giới Di Động | Web Scraping HTML bằng BeautifulSoup | tên, giá bán, giá gốc, màn hình, RAM, SSD, link |
| Tiki | API JSON công khai (GET) | tên, hãng, giá bán, giá gốc, link, ảnh |
| Người dùng | Form nhập tay / file CSV | tên, giá, link, ghi chú |

- Thu thập theo **danh sách từ khóa** (quản lý được trong ứng dụng): `laptop asus`, `laptop dell`, `laptop hp`,
  `laptop lenovo`, `laptop acer`, `laptop msi`, `macbook`.
- Mỗi lần chạy sinh ra một “ảnh chụp” giá → tích lũy thành **chuỗi thời gian**.
- Lần thu thập đầu tiên (11/12/2026): **291 laptop hợp lệ** (FPT Shop 279, Tiki 12; TGDĐ tạm thời chặn IP
  sau khi thử nghiệm quá nhiều request – collector đã được thêm giãn cách 3 giây và cơ chế tự ngắt).
- Dataset xuất ra: `data/laptop_prices_latest.csv`, `data/laptop_price_history_real.csv`.

## 3. Thiết kế hệ thống

```
[FPT Shop API] [TGDĐ HTML] [Tiki API] [Nhập tay/CSV]
        \           |          /            |
         collectors.py (requests, retry, BeautifulSoup)
                    |
         processing.py (pandas + regex: làm sạch, lọc, trích thông số)
                    |
         pipeline.py → db.py → SQLite (schema.sql)
                    |
         analysis.py (thống kê, z-score, IQR, ghép model)
                    |
         Streamlit (app.py + views/*) + Plotly
```

### 3.1 Cơ sở dữ liệu (SQLite)
- `sources(id, code, name, base_url)`
- `products(id, source_id→sources, external_id, name, brand, model_code, cpu, ram_gb, storage_gb, screen_inch, url, …)` – UNIQUE(source_id, external_id)
- `price_history(id, product_id→products ON DELETE CASCADE, price, original_price, discount_pct, collected_at, origin)`
- `price_alerts(id, product_id→products, target_price, note, created_at)`
- `keywords(id, keyword UNIQUE, max_items, active)`
- `crawl_logs(...)`; view `v_latest_price` (giá mới nhất mỗi sản phẩm)

### 3.2 Xử lý dữ liệu (pandas)
1. Ép kiểu giá về số (`pd.to_numeric`), bỏ dòng thiếu tên/giá, loại trùng theo (nguồn, mã SP).
2. Làm sạch tên: bỏ “Hàng chính hãng”, “Tặng kèm …”, khoảng trắng thừa.
3. **Lọc phụ kiện** (balo, sạc, chuột…) bằng từ khóa + khoảng giá hợp lệ 3–200 triệu.
4. Sửa dữ liệu vô lý: giá gốc < giá bán → gán giá gốc = giá bán.
5. **Trích xuất đặc trưng bằng regex**: dòng CPU (Core i5, Core Ultra 7, Ryzen AI, Apple M5…), RAM, SSD,
   kích thước màn hình, chuẩn hóa thương hiệu.
6. **Trích mã model (SKU)** để nhận diện cùng 1 sản phẩm giữa các website, VD:
   `Asus Vivobook 14 X1404VA Core 3 (EB2385W)` và `Asus Vivobook 14 X1404VA-EB2385W` → `EB2385W`.
   MacBook (không có mã) được ghép theo dòng máy + kích thước + chip + RAM + SSD.

### 3.3 Phân tích
- **Thống kê theo sản phẩm:** giá hiện tại, lần trước, % thay đổi, min, max, trung bình, độ lệch chuẩn, z-score.
- **Phát hiện giá cao/thấp theo lịch sử:** thấp/cao nhất lịch sử, giảm ≥ 5% so với lần trước, |z| ≥ 2.
- **Phát hiện bất thường theo thị trường:** chia phân khúc (CPU + RAM), giá ngoài [Q1 − 1.5·IQR, Q3 + 1.5·IQR].
- **So sánh nguồn:** pivot giá theo model × nguồn, chênh lệch tuyệt đối/%, nguồn rẻ nhất; so khớp tên gần đúng bằng `difflib`.
- **Chỉ số xu hướng giá:** mỗi sản phẩm quy về 100 tại ngày đầu, lấy trung vị theo nguồn theo ngày.

## 4. Chức năng ứng dụng

| Trang | Nội dung |
|---|---|
| Tổng quan | KPI, box plot giá theo nguồn, giá theo hãng/CPU, xu hướng giá, phân bố giảm giá, top biến động |
| Tìm kiếm & chi tiết | Tìm không dấu, bộ lọc, sắp xếp; biểu đồ lịch sử giá, tín hiệu, sản phẩm tương tự, tạo cảnh báo |
| So sánh nguồn | Cùng model – khác nguồn, tổng quan nguồn, so khớp gần đúng |
| Cảnh báo & bất thường | CRUD cảnh báo giá mục tiêu, danh sách bất thường theo lịch sử & thị trường |
| Quản lý dữ liệu | Thêm/xem/sửa/xóa/tìm kiếm sản phẩm, điểm giá, từ khóa; nhập/xuất CSV |
| Thu thập dữ liệu | Chạy thu thập có thanh tiến trình, nhật ký |

## 5. Kết quả

- Thu thập tự động ~290 laptop / lượt trong khoảng 1 phút; mọi lỗi mạng được ghi vào `crawl_logs`, không làm dừng chương trình.
- Trích xuất mã model cho ~78% sản phẩm → nền tảng cho so sánh giá giữa các nguồn.
- Giá trung vị laptop thu thập được ≈ 30 triệu ₫; mức giảm giá trung bình so với niêm yết ≈ 9–10%.
- 6 unit test cho phần xử lý dữ liệu (`python -m pytest`).
- *(Bổ sung ảnh chụp màn hình dashboard và số liệu sau ≥ 1 tuần thu thập thật vào đây.)*

## 6. Hạn chế & hướng phát triển

- Website có thể đổi cấu trúc HTML/API hoặc chặn IP → cần cập nhật collector; có thể dùng proxy/giãn cách lớn hơn.
- Tên sản phẩm FPT Shop ít thông số (RAM/SSD) → có thể gọi thêm API chi tiết sản phẩm.
- Ghép model dựa trên regex nên chưa phủ hết; có thể dùng thêm so khớp mờ (rapidfuzz) hoặc mô hình học máy.
- Dự báo giá (ARIMA/Prophet) và gửi thông báo email/Telegram khi đạt giá mục tiêu.
- Lịch sử giá mô phỏng (`python main.py simulate`) chỉ dùng để demo, luôn được đánh dấu và có thể xóa.
