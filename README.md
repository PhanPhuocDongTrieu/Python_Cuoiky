# Hệ thống theo dõi và phân tích giá Laptop

Đồ án cuối kỳ môn Python — **Đề tài 3: Hệ thống theo dõi và phân tích giá sản phẩm**, áp dụng cho nhóm sản phẩm **laptop**.

Hệ thống thu thập giá laptop từ **website** (HTML scraping), **dataset CSV** hoặc **dữ liệu mẫu** theo thời gian, lưu vào SQLite, rồi cung cấp tìm kiếm, so sánh giá giữa các nguồn, biểu đồ biến động, phát hiện giá cao/thấp bất thường và dashboard theo dõi.

![Biểu đồ biến động giá](docs/images/bieu_do_mau.png)

## Đáp ứng yêu cầu đề bài

| Yêu cầu | Cách thực hiện | Module |
|---|---|---|
| Thu thập giá từ website / API / dataset theo thời gian | `WebCollector` (requests + BeautifulSoup, cấu hình CSS selector), `CsvCollector`, `SampleCollector`; thu thập định kỳ bằng lệnh `watch` | `laptop_tracker/collectors/`, `collector_service.py` |
| Lưu lịch sử giá | SQLite: `products`, `sources`, `listings`, `price_history` (không ghi trùng cùng thời điểm) | `database.py` |
| Tìm kiếm sản phẩm | Theo từ khoá (không phân biệt dấu), hãng, khoảng giá, RAM, nguồn, còn hàng; sắp xếp | `search.py` |
| So sánh giá giữa các nguồn | Giá hiện tại, chênh lệch so với nơi rẻ nhất, min/max/TB 30 ngày, bảng chéo sản phẩm × nguồn, xếp hạng nguồn rẻ nhất | `compare.py` |
| Biểu đồ biến động giá | Plotly (tương tác) + Matplotlib (xuất PNG): đường giá từng nguồn, giá tốt nhất, trung bình trượt, chỉ số thị trường, phân bố theo hãng | `charts.py` |
| Phát hiện giá cao/thấp | So với mức thường (trung vị 14 ngày trước đó) ≥ ±10%, z-score, đỉnh/đáy lịch sử; đánh giá "Giá tốt / Bình thường / Giá cao" | `analysis.py` |
| Dashboard theo dõi | Streamlit 5 trang: Tổng quan, Tìm kiếm, Chi tiết & so sánh, Cảnh báo giá, Thu thập dữ liệu | `app.py` |

Quá trình làm được chia thành **7 checkpoint** (mỗi checkpoint là 1 commit + git tag `cp1`…`cp7`), xem [docs/KE_HOACH.md](docs/KE_HOACH.md).

## Cấu trúc thư mục

```
Python_Cuoiky/
├── app.py                        # Dashboard Streamlit
├── main.py                       # Giao diện dòng lệnh (CLI)
├── config/sources.json           # Cấu hình website cần thu thập (CSS selector)
├── data/
│   ├── sample/
│   │   ├── laptop_prices_sample.csv   # Dataset mẫu (giả lập) 120 ngày, 3 cửa hàng
│   │   └── demo_shop.html             # Trang HTML mẫu để chạy thử scraper
│   └── laptop_prices.db          # CSDL SQLite (tự tạo, không commit)
├── docs/KE_HOACH.md              # Kế hoạch & checkpoint
├── laptop_tracker/
│   ├── config.py                 # Cấu hình chung, ngưỡng cảnh báo
│   ├── database.py               # SQLite: lưu & truy vấn lịch sử giá
│   ├── collectors/
│   │   ├── base.py               # PriceRecord, BaseCollector, parse_price, parse_specs
│   │   ├── web_collector.py      # Thu thập từ website (tôn trọng robots.txt, có delay)
│   │   ├── csv_collector.py      # Thu thập từ dataset CSV
│   │   └── sample_generator.py   # Sinh dữ liệu mẫu
│   ├── collector_service.py      # Chạy collector, lưu CSDL, thu thập định kỳ
│   ├── search.py                 # Tìm kiếm
│   ├── compare.py                # So sánh giữa các nguồn
│   ├── analysis.py               # Thống kê, phát hiện giá cao/thấp
│   └── charts.py                 # Biểu đồ
└── tests/                        # 26 test (pytest)
```

## Cài đặt

Yêu cầu Python 3.10 trở lên.

```bash
python -m venv .venv
.venv\Scripts\activate            # Windows  (macOS/Linux: source .venv/bin/activate)
pip install -r requirements.txt
```

## Chạy nhanh

```bash
python main.py seed               # nạp dữ liệu mẫu 120 ngày (14 laptop × 3 cửa hàng)
python main.py collect            # thu thập thêm từ website trong config/sources.json
streamlit run app.py              # mở dashboard tại http://localhost:8501
```

## Các lệnh CLI

| Lệnh | Mô tả |
|---|---|
| `python main.py seed [--days 120]` | Nạp dữ liệu mẫu và ghi ra `data/sample/laptop_prices_sample.csv` |
| `python main.py import-csv <file.csv>` | Nhập dataset CSV (cột bắt buộc: `product, source, price, collected_at`) |
| `python main.py collect` | Thu thập 1 lần từ các website đang bật |
| `python main.py watch --every 60` | Thu thập định kỳ mỗi 60 phút (Ctrl+C để dừng) |
| `python main.py stats` | Số lượng sản phẩm / nguồn / bản ghi giá |
| `python main.py search dell --max-price 20000000 --ram 16` | Tìm kiếm sản phẩm |
| `python main.py compare "macbook air m2"` | So sánh giá 1 sản phẩm giữa các nguồn |
| `python main.py compare` | Bảng giá tất cả sản phẩm × nguồn |
| `python main.py analyze legion` | Thống kê + các lần giá bất thường của 1 sản phẩm |
| `python main.py alerts [--kind low\|high]` | Cảnh báo giá cao/thấp hiện tại |
| `python main.py chart "dell xps" -o bieu_do.png` | Xuất biểu đồ biến động giá ra PNG |

Tuỳ chọn chung: `--db <đường dẫn>` để dùng file CSDL khác, `-v` để in log chi tiết.

## Thêm website thật để thu thập

Mở `config/sources.json`, thêm (hoặc sửa mục mẫu `MauWebsiteThat`) với các CSS selector của trang danh sách laptop rồi đặt `"enabled": true`:

```json
{
  "name": "TenCuaHang",
  "enabled": true,
  "base_url": "https://www.ten-website.vn",
  "pages": ["https://www.ten-website.vn/laptop?page=1"],
  "delay": 3,
  "selectors": {
    "item": ".product-item",
    "name": ".product-name",
    "price": ".price",
    "link": "a",
    "out_of_stock": ".sold-out"
  }
}
```

Mở trang bằng trình duyệt → chuột phải vào sản phẩm → *Inspect* để tìm selector. `WebCollector` tự kiểm tra `robots.txt` và nghỉ giữa các request. Hãy đọc điều khoản sử dụng của website trước khi thu thập. Trang tải giá bằng JavaScript sẽ không đọc được bằng requests: khi đó dùng API của trang (nếu có) hoặc xuất dữ liệu ra CSV rồi dùng `import-csv`.

## Phát hiện giá cao / thấp

Với mỗi cặp (sản phẩm, nguồn), giá mới được so sánh với các điểm **trước đó**:

- **Mức thường** = trung vị 14 điểm gần nhất. Dùng trung vị để vài ngày khuyến mãi không làm lệch mốc, tránh báo nhầm "giá cao" khi hết khuyến mãi.
- **Giá thấp**: thấp hơn mức thường ≥ 10%, hoặc thấp nhất từ trước tới nay.
- **Giá cao**: cao hơn mức thường ≥ 10%, hoặc cao nhất từ trước tới nay.
- **Z-score** ≥ 2 (kèm lệch ≥ 5%) cũng được tính là bất thường.

Các ngưỡng có thể chỉnh trong `laptop_tracker/config.py`.

## Kiểm thử

```bash
pytest
```

## Ghi chú về dữ liệu

`TechZone`, `LaptopWorld`, `DigiMart` và `DemoShop` là **cửa hàng giả định**. Giá của chúng do `sample_generator.py` sinh ngẫu nhiên (seed cố định) để demo đầy đủ chức năng: có xu hướng giảm giá, đợt khuyến mãi, đợt tăng giá và ngày hết hàng. Đây không phải giá thật trên thị trường.
