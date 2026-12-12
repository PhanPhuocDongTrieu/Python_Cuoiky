"""Danh sách sản phẩm: tìm kiếm, lọc, sắp xếp; xem dạng lưới hoặc bảng."""
import math

import streamlit as st

from views.common import PRODUCT_COLUMNS, filter_bar, get_data, header_meta, search_mask
from views.ui import data_table, open_product, page_header, product_grid

PAGE_SIZE = 20

latest, history, overview = get_data()
page_header("Sản phẩm", f"{len(overview)} mẫu laptop đang được theo dõi", header_meta(history))
if overview.empty:
    st.info("Chưa có dữ liệu.")
    st.stop()

c1, c2, c3 = st.columns([3, 1.1, 0.9], vertical_alignment="bottom")
text = c1.text_input("Tìm kiếm", placeholder="Tên máy hoặc mã model, VD: vivobook 14, macbook air m4, 83UR00A4VN",
                     label_visibility="collapsed", key="q")
sort = c2.selectbox("Sắp xếp", ["Giá thấp → cao", "Giá cao → thấp", "Giảm giá nhiều nhất", "Vừa giảm giá"],
                    label_visibility="collapsed", key="sort")
view = c3.segmented_control("Kiểu xem", ["Lưới", "Bảng"], default="Lưới", label_visibility="collapsed",
                            key="view", width="stretch")

df = filter_bar(overview, key="prod")
df = df[search_mask(df["name"] + " " + df["model_code"].fillna(""), text)]
col, asc = {"Giá thấp → cao": ("price", True), "Giá cao → thấp": ("price", False),
            "Giảm giá nhiều nhất": ("discount_pct", False), "Vừa giảm giá": ("change_pct", True)}[sort]
df = df.sort_values(col, ascending=asc, na_position="last").reset_index(drop=True)

if df.empty:
    st.info("Không có sản phẩm phù hợp.")
    st.stop()

if view == "Bảng":
    st.caption(f"{len(df)} kết quả · chọn một dòng để mở chi tiết")
    event = data_table(
        df[["id", "name", "source_name", "brand", "cpu", "ram_gb", "storage_gb", "price", "discount_pct",
            "change_pct", "history_signal", "url"]],
        column_config=PRODUCT_COLUMNS, hide_index=True, height=620,
        on_select="rerun", selection_mode="single-row", key="prod_table")
    if event.selection.rows:
        open_product(df.iloc[event.selection.rows[0]]["id"])
else:
    pages = max(1, math.ceil(len(df) / PAGE_SIZE))
    page = min(st.session_state.get("prod_page", 1), pages)
    st.caption(f"{len(df)} kết quả · trang {page}/{pages}")
    product_grid(df.iloc[(page - 1) * PAGE_SIZE: page * PAGE_SIZE], cols=4, key="pg")
    if pages > 1:
        _, mid, _ = st.columns([2, 1, 2])
        mid.number_input("Trang", 1, pages, page, key="prod_page", label_visibility="collapsed")
