"""Trang Quản lý dữ liệu: CRUD sản phẩm, lịch sử giá, từ khóa; nhập/xuất CSV."""
import pandas as pd
import streamlit as st

from src import db
from src.processing import normalize_brand, specs_from_name
from views.common import SIM_KEY, PRODUCT_COLUMNS, get_data, header_meta, product_picker, refresh, search_mask
from views.ui import data_table, page_header, section, vnd

latest, history, overview = get_data()
page_header("Quản lý dữ liệu", "Thêm, sửa, xóa sản phẩm, lịch sử giá và từ khóa theo dõi", header_meta(history))

sim_on = st.toggle("Hiển thị dữ liệu mô phỏng trên toàn ứng dụng", value=st.session_state.get(SIM_KEY, True),
                   help="Lịch sử giá sinh bởi `python main.py simulate` để demo biểu đồ.")
if sim_on != st.session_state.get(SIM_KEY, True):
    st.session_state[SIM_KEY] = sim_on
    st.rerun()

tabs = st.tabs(["Sản phẩm", "Thêm thủ công", "Lịch sử giá", "Từ khóa theo dõi", "Nhập / Xuất CSV"])

# ===================================================================== Sản phẩm
with tabs[0]:
    if latest.empty:
        st.info("Chưa có sản phẩm.")
    else:
        q = st.text_input("Tìm theo tên", key="mg_q")
        view = latest[search_mask(latest["name"], q)]
        data_table(view[["id", "name", "source_name", "brand", "cpu", "ram_gb", "storage_gb", "model_code",
                           "price", "note", "url"]],
                     column_config={**PRODUCT_COLUMNS, "id": st.column_config.NumberColumn("ID", width=50),
                                    "name": st.column_config.TextColumn("Sản phẩm", width=290, pinned=True),
                                    "source_name": st.column_config.TextColumn("Nơi bán", width=105),
                                    "cpu": st.column_config.TextColumn("CPU", width=125),
                                    "note": st.column_config.TextColumn("Ghi chú", width=90)},
                     height=320)

        st.markdown("##### Sửa / xóa sản phẩm")
        pid = product_picker(view, "Chọn sản phẩm", key="mg_pick")
        if pid is not None:
            p = latest[latest["id"] == pid].iloc[0]
            with st.form("edit_product"):
                name = st.text_input("Tên", p["name"])
                c = st.columns(4)
                brand = c[0].text_input("Thương hiệu", p["brand"] or "")
                cpu = c[1].text_input("CPU", p["cpu"] or "")
                ram = c[2].number_input("RAM (GB)", 0, 256, int(p["ram_gb"]) if pd.notna(p["ram_gb"]) else 0)
                storage = c[3].number_input("SSD (GB)", 0, 8192,
                                            int(p["storage_gb"]) if pd.notna(p["storage_gb"]) else 0)
                c = st.columns(2)
                model = c[0].text_input("Mã model (dùng để ghép giữa các nguồn)", p["model_code"] or "")
                note = c[1].text_input("Ghi chú", p["note"] or "")
                b1, b2 = st.columns(2)
                if b1.form_submit_button("Lưu thay đổi", type="primary"):
                    db.update_product(int(pid), name=name.strip(), brand=brand or None, cpu=cpu or None,
                                      ram_gb=ram or None, storage_gb=storage or None,
                                      model_code=model.strip().upper() or None, note=note or None)
                    refresh()
                    st.success("Đã cập nhật.")
                    st.rerun()
                confirm = st.checkbox("Tôi chắc chắn muốn xóa sản phẩm này cùng toàn bộ lịch sử giá")
                if b2.form_submit_button("Xóa sản phẩm"):
                    if confirm:
                        db.delete_product(int(pid))
                        refresh()
                        st.rerun()
                    else:
                        st.warning("Hãy tick ô xác nhận trước khi xóa.")

# ============================================================= Thêm thủ công
with tabs[1]:
    st.caption("Ghi nhận giá từ nguồn khác (cửa hàng ngoài, sàn TMĐT khác...). "
               "Thông số CPU/RAM/SSD/mã model được tự động trích từ tên.")
    with st.form("add_manual", clear_on_submit=True):
        name = st.text_input("Tên sản phẩm *", placeholder="VD: Laptop Asus Vivobook 14 X1404VA i5 1335U 16GB 512GB (EB2385W)")
        c = st.columns(3)
        price = c[0].number_input("Giá bán (₫) *", min_value=0, step=100_000)
        orig = c[1].number_input("Giá niêm yết (₫)", min_value=0, step=100_000)
        brand = c[2].text_input("Thương hiệu (để trống = tự nhận diện)")
        url = st.text_input("Link / địa chỉ cửa hàng")
        note = st.text_input("Ghi chú")
        if st.form_submit_button("Thêm", type="primary"):
            if not name.strip() or price <= 0:
                st.error("Cần nhập tên và giá > 0.")
            else:
                specs = specs_from_name(name)
                pid = db.add_manual_product(name.strip(), brand or normalize_brand(None, name), url or None,
                                            note or None, specs, int(price), int(orig) if orig else None)
                refresh()
                st.success(f"Đã thêm sản phẩm #{pid}. Thông số nhận diện: {specs}")

# ============================================================== Lịch sử giá
with tabs[2]:
    pid = product_picker(latest, "Sản phẩm", key="hist_pick")
    if pid is not None:
        h = history[history["product_id"] == pid].sort_values("collected_at", ascending=False)
        data_table(h[["record_id", "collected_at", "price", "original_price", "discount_pct", "origin"]],
                     hide_index=True, column_config={
                         "record_id": "ID", "collected_at": "Thời điểm",
                         "price": st.column_config.NumberColumn("Giá (₫)", format="localized"),
                         "original_price": st.column_config.NumberColumn("Giá niêm yết (₫)", format="localized"),
                         "discount_pct": st.column_config.NumberColumn("Giảm", format="%.1f%%"),
                         "origin": "Nguồn gốc"})
        c1, c2 = st.columns(2)
        with c1.form("add_price", clear_on_submit=True):
            st.markdown("**Thêm điểm giá**")
            p_new = st.number_input("Giá (₫)", min_value=1, value=int(latest.loc[latest["id"] == pid, "price"].iloc[0]),
                                    step=100_000)
            d_new = st.date_input("Ngày")
            if st.form_submit_button("Thêm"):
                db.add_price_record(pid, int(p_new), None, f"{d_new} 12:00:00")
                refresh()
                st.rerun()
        if not h.empty:
            with c2.form("edit_price"):
                st.markdown("**Sửa / xóa điểm giá**")
                rid = st.selectbox("Bản ghi", h["record_id"],
                                   format_func=lambda r: f"#{r} – {h.loc[h.record_id == r, 'collected_at'].iloc[0]:%d/%m/%Y %H:%M}"
                                                         f" – {vnd(h.loc[h.record_id == r, 'price'].iloc[0])}")
                p_edit = st.number_input("Giá mới (₫)", min_value=1, step=100_000,
                                         value=int(h["price"].iloc[0]))
                b1, b2 = st.columns(2)
                if b1.form_submit_button("Lưu"):
                    orig = h.loc[h.record_id == rid, "original_price"].iloc[0]
                    db.update_price_record(int(rid), int(p_edit), None if pd.isna(orig) else int(orig))
                    refresh()
                    st.rerun()
                if b2.form_submit_button("Xóa"):
                    db.delete_price_record(int(rid))
                    refresh()
                    st.rerun()

    st.divider()
    n_sim = int((db.query_df("SELECT COUNT(*) AS n FROM price_history WHERE origin='simulated'"))["n"].iloc[0])
    st.markdown(f"**Dữ liệu mô phỏng:** {n_sim:,} điểm giá")
    if n_sim and st.button("Xóa toàn bộ dữ liệu mô phỏng"):
        db.delete_simulated_history()
        refresh()
        st.rerun()

# ================================================================== Từ khóa
with tabs[3]:
    st.caption("Bộ thu thập sẽ tìm kiếm trên mỗi nguồn theo các từ khóa đang bật.")
    kw = db.get_keywords()
    data_table(kw, hide_index=True, column_config={
        "id": "ID", "keyword": "Từ khóa", "max_items": "Số SP tối đa / nguồn",
        "active": st.column_config.CheckboxColumn("Đang bật"), "created_at": "Tạo lúc"})
    c1, c2 = st.columns(2)
    with c1.form("add_kw", clear_on_submit=True):
        st.markdown("**Thêm từ khóa**")
        new_kw = st.text_input("Từ khóa", placeholder="VD: laptop gaming, thinkpad")
        new_max = st.number_input("Số SP tối đa", 5, 200, 40)
        if st.form_submit_button("Thêm"):
            try:
                db.add_keyword(new_kw, int(new_max))
                st.rerun()
            except Exception as exc:
                st.error(f"Không thêm được: {exc}")
    if not kw.empty:
        with c2.form("edit_kw"):
            st.markdown("**Sửa / xóa từ khóa**")
            kid = st.selectbox("Từ khóa", kw["id"], format_func=lambda i: kw.loc[kw.id == i, "keyword"].iloc[0])
            row = kw[kw["id"] == kid].iloc[0]
            e_kw = st.text_input("Nội dung", row["keyword"])
            e_max = st.number_input("Số SP tối đa", 5, 200, int(row["max_items"]))
            e_act = st.checkbox("Đang bật", bool(row["active"]))
            b1, b2 = st.columns(2)
            if b1.form_submit_button("Lưu"):
                db.update_keyword(int(kid), e_kw, int(e_max), e_act)
                st.rerun()
            if b2.form_submit_button("Xóa"):
                db.delete_keyword(int(kid))
                st.rerun()

# ============================================================ Nhập / Xuất CSV
with tabs[4]:
    st.markdown("**Xuất dữ liệu**")
    c1, c2 = st.columns(2)
    c1.download_button("Tải giá mới nhất (CSV)", latest.to_csv(index=False).encode("utf-8-sig"),
                       "laptop_latest_prices.csv", "text/csv", disabled=latest.empty)
    c2.download_button("Tải toàn bộ lịch sử giá (CSV)", history.to_csv(index=False).encode("utf-8-sig"),
                       "laptop_price_history.csv", "text/csv", disabled=history.empty)

    st.markdown("**Nhập sản phẩm từ CSV** — cột bắt buộc: `name`, `price`; tùy chọn: `original_price`, `brand`, `url`, `note`. Để nhập *dataset lịch sử giá* (nhiều nguồn, nhiều thời điểm) dùng `python main.py import-csv <file>`.")
    up = st.file_uploader("Chọn file CSV", type="csv")
    if up is not None:
        try:
            data = pd.read_csv(up)
        except Exception as exc:
            st.error(f"Không đọc được file: {exc}")
            data = None
        if data is not None:
            missing = {"name", "price"} - set(data.columns)
            if missing:
                st.error(f"Thiếu cột: {', '.join(missing)}")
            else:
                data["price"] = pd.to_numeric(data["price"], errors="coerce")
                data = data.dropna(subset=["name", "price"])
                data = data[data["price"] > 0]
                data_table(data.head(20), hide_index=True)
                if st.button(f"Nhập {len(data)} dòng", type="primary"):
                    for r in data.to_dict("records"):
                        orig = pd.to_numeric(r.get("original_price"), errors="coerce")
                        db.add_manual_product(
                            str(r["name"]).strip(),
                            r.get("brand") if isinstance(r.get("brand"), str) else normalize_brand(None, str(r["name"])),
                            r.get("url") if isinstance(r.get("url"), str) else None,
                            r.get("note") if isinstance(r.get("note"), str) else None,
                            specs_from_name(str(r["name"])), int(r["price"]),
                            None if pd.isna(orig) else int(orig))
                    refresh()
                    st.success(f"Đã nhập {len(data)} sản phẩm.")
