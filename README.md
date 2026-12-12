# Hệ thống theo dõi và phân tích giá Laptop

Đồ án cuối kỳ môn Python — **Đề tài 3: Hệ thống theo dõi và phân tích giá sản phẩm**, áp dụng cho **laptop**.

![Biểu đồ biến động giá xuất bằng `python main.py chart`](docs/images/bieu_do_mau.png)

Ứng dụng Python thu thập giá laptop **theo thời gian** từ nhiều website bán lẻ tại Việt Nam, lưu lịch sử
vào CSDL SQLite, phân tích – phát hiện giá cao/thấp bất thường, so sánh giá giữa các nguồn và hiển thị
trên dashboard Streamlit.

```
Nguồn dữ liệu → Thu thập → Làm sạch/xử lý → CSDL SQLite → Phân tích → Trực quan hóa → Ứng dụng Streamlit
(API + HTML   collectors   processing.py    db.py        analysis.py   Plotly          app.py + views/
 + CSV)        importers                                                 Matplotlib      main.py (CLI)
```

## 1. Nguồn dữ liệu

| Nguồn | Cách lấy | Endpoint | Ghi chú |
|---|---|---|---|
| **FPT Shop** | API JSON (POST) | `papi.fptshop.com.vn/gw/v1/public/fulltext-search-service/search` | Lọc ngành hàng `may-tinh-xach-tay/` |
| **Thế Giới Di Động** | **Web Scraping** HTML (BeautifulSoup) | `thegioididong.com/tim-kiem?key=...` → trang danh mục, phân trang `?p=N` | Lấy cả giá gốc + RAM/SSD/màn hình. Website chặn IP nếu gửi request dồn dập → collector nghỉ 3 giây giữa các request |
| **Tiki** | API JSON (GET) | `tiki.vn/api/v2/products?q=...` | Tiki bán ít laptop, kết quả lẫn nhiều phụ kiện → lọc ở bước làm sạch |
| **Website bất kỳ** | Web Scraping theo **CSS selector** khai báo trong `config/sources.json` | URL hoặc file HTML | Tôn trọng `robots.txt`, nghỉ giữa các trang; thêm website mới không cần sửa code |
| **Dataset CSV** | `python main.py import-csv <file>` | — | Cột bắt buộc `product, source, price, collected_at`; nhập lại không bị trùng |
| **Nhập tay** | Form trên giao diện | — | Ghi nhận giá từ cửa hàng khác |

`data/laptop_price_history_real.csv` là **dataset giá thật** đã thu thập (803 laptop); app tự nạp file này khi CSDL còn trống.
`data/sample/laptop_prices_sample.csv` là dataset **giả lập** 120 ngày × 3 cửa hàng mẫu (dùng để thử `import-csv --origin simulated`).

Đây là các API/trang công khai mà chính website dùng để hiển thị kết quả tìm kiếm; ứng dụng chỉ đọc dữ liệu
công khai, có giãn cách giữa các request, phục vụ mục đích học tập.

## 2. Cài đặt

Yêu cầu: Python ≥ 3.10.

```bash
python -m venv .venv
# Windows
.venv\Scripts\activate
# macOS / Linux
source .venv/bin/activate

pip install -r requirements.txt
```

## 3. Chạy chương trình

```bash
# (1) Mở giao diện web — lần đầu tự nạp dataset giá thật vào data/price_tracker.db
streamlit run app.py

# (2) Thu thập giá mới nhất (khoảng 1–3 phút)
python main.py collect

# (3) (Tùy chọn) Sinh lịch sử giá MÔ PHỎNG 45 ngày để demo biểu đồ khi mới thu thập được vài ngày
python main.py simulate --days 45
```

Trình duyệt sẽ mở `http://localhost:8501`. Cũng có thể bấm **Quản trị → Thu thập → Thu thập ngay** trên giao diện.

> Dữ liệu mô phỏng luôn được đánh dấu `origin = 'simulated'`, có cảnh báo trên giao diện, có công tắc
> bật/tắt và nút xóa trong trang *Quản trị → Dữ liệu*.

### Thu thập tự động theo lịch (để có lịch sử giá thật)

```bash
python main.py collect --every 360            # lặp mỗi 6 giờ (giữ cửa sổ mở)
python main.py collect --sources fptshop tiki # chỉ một số nguồn
python main.py collect -k "laptop gaming" -n 30
```

- **Windows Task Scheduler**: Action = `...\.venv\Scripts\python.exe`, Arguments = `main.py collect`,
  Start in = thư mục dự án.
- **cron (Linux/macOS)**: `0 8,20 * * * cd /path/du_an && .venv/bin/python main.py collect`

### Các lệnh CLI

| Lệnh | Mô tả |
|---|---|
| `python main.py collect [--every N]` | Thu thập FPT Shop, TGDĐ, Tiki + website đang bật trong `config/sources.json` |
| `python main.py web` | Chỉ thu thập các website cấu hình bằng CSS selector |
| `python main.py import-csv <file> [--origin dataset\|simulated]` | Nhập dataset lịch sử giá |
| `python main.py export-csv [file]` | Xuất lịch sử giá thật ra CSV (nhập lại được) |
| `python main.py simulate --days 45` | Sinh lịch sử giá mô phỏng |
| `python main.py stats` | Số sản phẩm / nguồn / điểm giá |
| `python main.py search vivobook --max-price 20000000 --ram 16` | Tìm kiếm (không phân biệt dấu) |
| `python main.py compare` / `compare "83UQ003NVN"` | So sánh giá giữa các nơi bán |
| `python main.py analyze <ID/tên>` | Thống kê + các lần giá bất thường của 1 sản phẩm |
| `python main.py alerts [--kind low\|high]` | Sản phẩm đang có giá thấp / cao bất thường |
| `python main.py chart <ID/tên> -o bieu_do.png` | Xuất biểu đồ biến động giá ra PNG (Matplotlib) |

### Phát hiện giá cao / thấp

- **Theo lịch sử của chính sản phẩm**: chạm đáy / đỉnh lịch sử, giảm ≥ 5% so với lần trước, z-score ≥ 2.
- **Theo "mức giá thường"**: trung vị 14 lần ghi nhận *trước đó*; lệch ≥ 10% (hoặc z ≥ 2 và lệch ≥ 5%) là điểm
  bất thường, được đánh dấu ▲▼ trên biểu đồ. Dùng trung vị để vài ngày khuyến mãi không kéo lệch mốc,
  tránh báo nhầm "giá cao" khi hết khuyến mãi.
- **Theo thị trường**: trong cùng phân khúc (CPU + RAM), giá nằm ngoài khoảng IQR.

Các ngưỡng chỉnh trong `src/config.py`.

### Kiểm thử

```bash
python -m pytest -q
```

## 4. Chức năng

Giao diện tham khảo các trang theo dõi giá như Keepa, CamelCamelCamel, PriceSpy: thanh điều hướng trên cùng,
lưới thẻ sản phẩm có ảnh, trang chi tiết có biểu đồ lịch sử giá và bảng so sánh nơi bán.

| Trang | Chức năng |
|---|---|
| **Tổng quan** | KPI (có sparkline), **chỉ số giá nối chuỗi** theo nơi bán (30/90 ngày/tất cả), top giảm mạnh, ưu đãi nổi bật, phân bố giá theo nơi bán & hãng |
| **Sản phẩm** | Tìm không dấu theo tên/mã model, bộ lọc nơi bán/hãng/CPU/RAM/khoảng giá, sắp xếp, xem dạng **lưới thẻ** hoặc **bảng**, phân trang |
| **Chi tiết sản phẩm** (`/product?id=...`) | Giá hiện tại, thấp/cao nhất, **biểu đồ biến động giá**, các lần đổi giá, **so sánh nơi bán** cùng model, sản phẩm cùng phân khúc, đặt báo giá |
| **So sánh giá** | Ghép **cùng model ở nhiều website** → giá từng nơi, chênh lệch, nơi rẻ nhất, lịch sử song song; mặt bằng giá theo hãng |
| **Theo dõi giá** | CRUD cảnh báo giá mục tiêu; **phát hiện giá cao/thấp** theo lịch sử (min/max, z-score, giảm ≥5%, lệch ≥10% so với mức giá thường) và theo phân khúc (IQR) |
| **Quản trị → Dữ liệu** | **Thêm / xem / sửa / xóa / tìm kiếm** sản phẩm, điểm giá, từ khóa; nhập/xuất CSV; bật/tắt & xóa dữ liệu mô phỏng |
| **Quản trị → Thu thập** | Tình trạng từng nguồn, chạy thu thập có thanh tiến trình, website cấu hình bằng CSS selector, nhật ký |

## 5. Cấu trúc thư mục

```
Python_Cuoiky/
├── app.py               # Điểm khởi chạy Streamlit (điều hướng các trang)
├── main.py              # CLI: thu thập, nhập/xuất CSV, tìm kiếm, so sánh, phân tích, xuất biểu đồ
├── config/sources.json  # Website thu thập thêm bằng CSS selector
├── schema.sql           # Schema CSDL
├── requirements.txt
├── src/
│   ├── config.py        # Cấu hình, ngưỡng phân tích
│   ├── collectors.py    # Thu thập: FPT Shop (API), TGDĐ (scraping), Tiki (API)
│   ├── processing.py    # Làm sạch, lọc phụ kiện, trích CPU/RAM/SSD/màn hình/mã model
│   ├── pipeline.py      # Thu thập → làm sạch → lưu CSDL
│   ├── importers.py     # Website theo CSS selector, nhập/xuất dataset CSV
│   ├── db.py            # Kết nối SQLite + CRUD
│   ├── analysis.py      # Thống kê, phát hiện bất thường, ghép model giữa các nguồn
│   ├── charts.py        # Xuất biểu đồ PNG (Matplotlib)
│   └── simulate.py      # Sinh lịch sử giá mô phỏng
├── .streamlit/config.toml  # Theme: màu, font Be Vietnam Pro, bo góc
├── views/               # Giao diện Streamlit
│   ├── ui.py            # CSS, thẻ sản phẩm, nhãn, template biểu đồ dùng chung
│   ├── common.py        # Nạp dữ liệu (cache), bộ lọc, chọn sản phẩm
│   ├── dashboard.py     # Tổng quan thị trường
│   ├── products.py      # Danh sách sản phẩm (lưới / bảng)
│   ├── product.py       # Chi tiết sản phẩm (?id=...)
│   ├── compare.py       # So sánh giá giữa nơi bán
│   ├── alerts.py        # Theo dõi giá & giá bất thường
│   ├── manage.py        # Quản trị dữ liệu (CRUD)
│   └── collect.py       # Quản trị thu thập
├── tests/               # Unit test (pytest) + trang HTML mẫu
├── data/                # dataset giá thật (CSV), data/sample/ dữ liệu mẫu; price_tracker.db tự tạo
└── docs/                # Kế hoạch & checkpoint, báo cáo, phân công
```

## 6. Cơ sở dữ liệu

SQLite (`data/price_tracker.db`), schema trong [`schema.sql`](schema.sql):

- `sources` – nguồn dữ liệu
- `products` – sản phẩm (duy nhất theo `source_id + external_id`), kèm thông số đã trích xuất
- `price_history` – mỗi lần thu thập là 1 dòng (giá, giá gốc, % giảm, thời điểm, `origin`)
- `price_alerts` – cảnh báo giá mục tiêu
- `keywords` – từ khóa theo dõi
- `crawl_logs` – nhật ký thu thập
- View `v_latest_price` – giá mới nhất của từng sản phẩm

## 7. Triển khai lên Internet (Streamlit Community Cloud)

1. Đưa repo lên GitHub (app tự nạp `data/laptop_price_history_real.csv` khi CSDL trống).
2. Vào https://share.streamlit.io → *New app* → chọn repo, file `app.py`.
3. Lưu ý: ổ đĩa trên Streamlit Cloud không bền vững – dữ liệu thêm trên bản online có thể mất khi app khởi động lại;
   website bán lẻ cũng có thể chặn IP của máy chủ cloud. Bản chạy local là bản đầy đủ.

## 8. Quá trình thực hiện

Dự án gộp hai nhánh làm song song của nhóm (xem [docs/KE_HOACH.md](docs/KE_HOACH.md)):

- `cp1`–`cp7` (*laptop_tracker*): khung dự án, CSDL, thu thập website theo CSS selector + dataset CSV, tìm kiếm,
  so sánh nguồn, phát hiện giá bất thường theo trung vị trượt, biểu đồ Plotly/Matplotlib, CLI, test.
- `cp8` (gộp): thu thập **dữ liệu thật** từ FPT Shop, TGDĐ, Tiki; làm sạch & trích thông số bằng regex; ghép cùng
  model giữa các nơi bán; giao diện Streamlit nhiều trang có CRUD; giữ lại và chuyển các phần riêng của
  *laptop_tracker* (website theo cấu hình, nhập/xuất CSV, mức giá thường, CLI, xuất PNG) sang kiến trúc chung.
