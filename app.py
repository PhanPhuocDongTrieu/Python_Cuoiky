"""Điểm khởi chạy ứng dụng Streamlit:  streamlit run app.py"""
import streamlit as st

from src import config, db
from src.importers import import_price_csv
from views.ui import inject_css

st.set_page_config(page_title="LapPrice · Theo dõi giá laptop", page_icon=":material/monitoring:",
                   layout="wide", initial_sidebar_state="collapsed")
db.init_db()
# Lần chạy đầu (CSDL trống, VD vừa clone repo): nạp sẵn dataset giá thật đã thu thập
if db.query_df("SELECT COUNT(*) AS n FROM products")["n"].iloc[0] == 0 and config.REAL_DATASET.exists():
    with st.spinner("Đang nạp dataset giá laptop lần đầu..."):
        import_price_csv(config.REAL_DATASET, origin="crawl")
inject_css()

pages = {
    "": [
        st.Page("views/dashboard.py", title="Tổng quan", icon=":material/space_dashboard:", default=True),
        st.Page("views/products.py", title="Sản phẩm", icon=":material/laptop_chromebook:"),
        st.Page("views/compare.py", title="So sánh giá", icon=":material/compare_arrows:"),
        st.Page("views/alerts.py", title="Theo dõi giá", icon=":material/notifications:"),
        st.Page("views/product.py", title="Chi tiết sản phẩm", visibility="hidden"),
    ],
    "Quản trị": [
        st.Page("views/manage.py", title="Dữ liệu", icon=":material/database:"),
        st.Page("views/collect.py", title="Thu thập", icon=":material/cloud_download:"),
    ],
}

st.navigation(pages, position="top").run()
