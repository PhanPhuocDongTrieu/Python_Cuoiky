"""Làm sạch & chuẩn hóa dữ liệu thô bằng pandas + regex.

Các bước:
 1. Chuẩn hóa kiểu dữ liệu (giá -> số nguyên), bỏ dòng thiếu tên/giá.
 2. Làm sạch tên (bỏ "Hàng chính hãng", quà tặng, khoảng trắng thừa).
 3. Lọc bỏ phụ kiện (balo, chuột, sạc, RAM rời...) và giá ngoài khoảng hợp lệ.
 4. Chuẩn hóa thương hiệu, trích xuất thông số: CPU, RAM, ổ cứng, màn hình, mã model.
 5. Loại trùng theo (nguồn, mã sản phẩm).
"""
from __future__ import annotations

import re
import unicodedata
from difflib import SequenceMatcher

import pandas as pd

from . import config

KNOWN_BRANDS = ["Apple", "Asus", "Acer", "Dell", "HP", "Lenovo", "MSI", "LG", "Gigabyte",
                "Microsoft", "Samsung", "Huawei", "Xiaomi", "Masstel", "Avita", "Razer"]

# Từ cho biết đây là phụ kiện chứ không phải laptop
ACCESSORY_WORDS = [
    "balo", "ba lô", "túi", "chuột", "bàn phím", "sạc", "adapter", "cáp", "miếng dán",
    "dán màn", "đế tản", "giá đỡ", "kệ", "tai nghe", "loa", "pin laptop", "ram laptop",
    "ssd", "ốp", "case", "bao da", "cường lực", "skin", "lót chuột", "hub", "webcam",
    "màn hình rời", "thay thế", "linh kiện", "quạt tản", "bút", "stylus", "dock",
]
LAPTOP_WORDS = ["laptop", "macbook", "notebook", "máy tính xách tay", "vivobook", "zenbook",
                "thinkpad", "ideapad", "inspiron", "vostro", "latitude", "pavilion", "probook",
                "elitebook", "aspire", "nitro", "predator", "swift", "rog", "tuf", "legion",
                "yoga", "modern", "katana", "victus", "omen", "expertbook", "xps", "envy"]

NAME_NOISE = [
    r"\(?\s*hàng chính hãng\s*\)?", r"-\s*hàng chính hãng", r"chính hãng", r"hàng mới",
    r"tặng kèm.*$", r"\+\s*quà.*$", r"bảo hành.*$", r"mới\s*100%",
]

VALID_RAM = {4, 8, 12, 16, 18, 24, 32, 36, 48, 64, 96, 128}


def strip_accents(text: str) -> str:
    text = unicodedata.normalize("NFD", text)
    text = "".join(c for c in text if unicodedata.category(c) != "Mn")
    return text.replace("đ", "d").replace("Đ", "D")


def clean_name(name: str) -> str:
    name = str(name or "")
    for pattern in NAME_NOISE:
        name = re.sub(pattern, "", name, flags=re.IGNORECASE)
    name = re.sub(r"\s+", " ", name)
    return name.strip(" -–|,")


ACCESSORY_PREFIX = re.compile(
    r"^(balo|ba lô|túi|chuột|bàn phím|sạc|adapter|ram|ssd|ổ cứng|đế|giá đỡ|miếng dán|pin|"
    r"màn hình|bản lề|vỏ|cáp|tai nghe|loa|hub|ốp|bao)\b"
)


def is_laptop(name: str) -> bool:
    """Tên phải có dấu hiệu laptop; nếu có từ phụ kiện thì không được bắt đầu bằng phụ kiện.
    (Lưu ý: 'SSD' vẫn xuất hiện trong cấu hình laptop nên không loại chỉ vì chứa từ đó.)"""
    low = name.lower()
    if not any(w in low for w in LAPTOP_WORDS):
        return False
    if any(w in low for w in ACCESSORY_WORDS) and ACCESSORY_PREFIX.match(low):
        return False
    return True


def normalize_brand(brand: str | None, name: str) -> str:
    text = f"{brand or ''} {name}".lower()
    if "macbook" in text or "apple" in text:
        return "Apple"
    for b in KNOWN_BRANDS:
        if re.search(rf"\b{b.lower()}\b", text):
            return b
    return (brand or "Khác").strip().title() or "Khác"


def parse_cpu(name: str) -> str:
    n = name.lower()
    rules = [
        (r"ultra\s*9|\bu9\b", "Intel Core Ultra 9"), (r"ultra\s*7|\bu7\b", "Intel Core Ultra 7"),
        (r"ultra\s*5|\bu5\b", "Intel Core Ultra 5"),
        (r"core\s*7\b", "Intel Core 7"), (r"core\s*5\b", "Intel Core 5"), (r"core\s*3\b", "Intel Core 3"),
        # \bi5\b hoặc i5-1235U / i5 1334U (tránh nhầm với mã model như "SFA14-I31")
        (r"\bi9(?:[-\s]?\d{4,5}[a-z]*)?\b", "Intel Core i9"), (r"\bi7(?:[-\s]?\d{4,5}[a-z]*)?\b", "Intel Core i7"),
        (r"\bi5(?:[-\s]?\d{4,5}[a-z]*)?\b", "Intel Core i5"), (r"\bi3(?:[-\s]?\d{4,5}[a-z]*)?\b", "Intel Core i3"),
        (r"ai\s*max", "AMD Ryzen AI Max"),
        (r"ryzen\s*a[il]\b|\br[579]\s*ai\b|\bai\s*[579]\s*\d{3}", "AMD Ryzen AI"),
        (r"ryzen\s*9|\br9\b", "AMD Ryzen 9"), (r"ryzen\s*7|\br7\b", "AMD Ryzen 7"),
        (r"ryzen\s*5|\br5\b", "AMD Ryzen 5"), (r"ryzen\s*3|\br3\b", "AMD Ryzen 3"),
        (r"\bm5\b", "Apple M5"), (r"\bm4\b", "Apple M4"), (r"\bm3\b", "Apple M3"),
        (r"\bm2\b", "Apple M2"), (r"\bm1\b", "Apple M1"), (r"\ba1[78]\s*pro\b", "Apple A-series"),
        (r"snapdragon|\bx\s*elite|\bx\s*plus", "Snapdragon X"),
        (r"celeron|pentium|\bn\d{3,4}\b", "Intel Celeron/Pentium/N"),
    ]
    for pattern, label in rules:
        if re.search(pattern, n):
            return label
    return "Khác"


def parse_ram_storage(name: str) -> tuple[int | None, int | None]:
    """RAM: số GB nhỏ (<=128) xuất hiện đầu tiên; ổ cứng: số GB >= 128 hoặc TB."""
    n = name.upper()
    ram, storage = None, None
    # (?<![A-Z\d.]) : con số phải đứng riêng, tránh dính "M5 16GB" -> "516GB"
    for value, unit in re.findall(r"(?<![A-Z\d.])(\d{1,4})\s*(GB|TB)\b", n):
        v = int(value) * (1024 if unit == "TB" else 1)
        if ram is None and v in VALID_RAM and v < 128:
            ram = v
        elif storage is None and v >= 128:
            storage = v
    return ram, storage


def parse_screen(name: str) -> float | None:
    m = re.search(r"(1[0-8](?:[.,]\d)?)\s*(?:\"|”|''|inch|in\b)", name, flags=re.IGNORECASE)
    if not m:
        m = re.search(r"\b(?:vivobook|zenbook|ideapad|aspire|book)\s*(1[3-6])\b", name, flags=re.IGNORECASE)
    if m:
        return float(m.group(1).replace(",", "."))
    return None


NOT_SKU = re.compile(
    r"^(\d{3,5}(U|H|HX|HS|HK|P|K|KF|V|G\d)"     # mã CPU: 1334U, 13900H, 7530U, 1115G4
    r"|\d+(GB|TB|W|HZ|CPU|GPU|MAH|INCH)"         # dung lượng, công suất...
    r"|RTX\d+|GTX\d+|WIN\d+|GEN\d+|ULTRA\d+|CORE\d+|RYZEN\d+)$"   # tên dòng CPU viết liền
)


def _is_sku(token: str, min_len: int = 6) -> bool:
    return (len(token) >= min_len and bool(re.search(r"\d", token))
            and bool(re.search(r"[A-Z]", token)) and not NOT_SKU.match(token)
            and not re.search(r"GB|CPU|GPU|INCH", token))


def extract_model_code(name: str) -> str | None:
    """Trích "mã SKU" để nhận diện cùng 1 sản phẩm ở các nguồn khác nhau.

    Các website thường ghi mã trong ngoặc: "Asus Vivobook 14 X1404VA Core 3 (EB2385W)",
    hoặc nối bằng gạch ngang: "Asus Vivobook 14 X1404VA-EB2385W". Cả hai đều cho ra EB2385W.
    """
    upper = strip_accents(name).upper()
    for part in reversed(re.findall(r"\(([^)]+)\)", upper)):
        part = re.sub(r"-\d+Y$", "", part.strip())            # bỏ hậu tố bảo hành "-2Y"
        key = re.sub(r"[^A-Z0-9]", "", part)
        if _is_sku(key, min_len=5):
            return key
    tokens = [t for t in re.split(r"[^A-Z0-9]+", upper) if _is_sku(t)]
    return tokens[-1] if tokens else None


def apple_key(name: str, cpu: str, ram: int | None, storage: int | None, screen: float | None) -> str | None:
    """MacBook không có mã SKU trong tên -> ghép theo dòng máy + kích thước + chip + RAM + SSD."""
    low = name.lower()
    line = "AIR" if "air" in low else "PRO" if "pro" in low.replace("a18 pro", "") else "NEO" if "neo" in low else None
    if not line or pd.isna(ram) or pd.isna(storage):        # pd.isna bắt được cả None lẫn NaN
        return None
    if pd.notna(screen):
        size = int(screen)
    else:
        m = re.search(r"\b(13|14|15|16)\b", low)
        size = m.group(1) if m else "?"
    return f"MB{line}-{size}-{cpu.replace('Apple ', '')}-{int(ram)}G-{int(storage)}G"


def normalize_for_match(name: str) -> str:
    text = strip_accents(name).lower()
    text = re.sub(r"\b(laptop|may tinh xach tay|notebook|chinh hang|hang|moi)\b", " ", text)
    text = re.sub(r"[^a-z0-9]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def similarity(a: str, b: str) -> float:
    return SequenceMatcher(None, normalize_for_match(a), normalize_for_match(b)).ratio()


def clean_items(raw: list[dict]) -> pd.DataFrame:
    """Biến danh sách dict thô thành DataFrame sạch, sẵn sàng lưu CSDL."""
    cols = ["source", "external_id", "name", "brand", "price", "original_price",
            "url", "image_url", "keyword", "specs_text"]
    df = pd.DataFrame(raw, columns=cols)
    if df.empty:
        return df

    df["price"] = pd.to_numeric(df["price"], errors="coerce")
    df["original_price"] = pd.to_numeric(df["original_price"], errors="coerce")
    df = df.dropna(subset=["name", "price", "external_id"])
    df["name"] = df["name"].map(clean_name)
    df["specs_text"] = df["specs_text"].astype("object").fillna("").astype(str)

    # Tiki tìm theo từ khóa nên lẫn phụ kiện -> lọc theo tên; các nguồn khác đã là danh mục laptop
    df = df[df["source"].ne("tiki") | df["name"].map(is_laptop)]
    df = df[df["price"].between(config.MIN_LAPTOP_PRICE, config.MAX_LAPTOP_PRICE)]

    # Giá gốc nhỏ hơn giá bán là vô lý -> coi như không có giảm giá
    bad_orig = df["original_price"].isna() | (df["original_price"] < df["price"])
    df.loc[bad_orig, "original_price"] = df.loc[bad_orig, "price"]

    df["price"] = df["price"].astype("int64")
    df["original_price"] = df["original_price"].astype("int64")
    df["brand"] = [normalize_brand(b, n) for b, n in zip(df["brand"], df["name"])]
    df["cpu"] = (df["name"] + " " + df["specs_text"]).map(parse_cpu)
    # Thông số lấy từ tên + phần mô tả ngắn (TGDĐ có "14 inch RAM 16 GB SSD 512 GB")
    full_text = df["name"] + " " + df["specs_text"]
    ram_storage = full_text.map(parse_ram_storage)
    df["ram_gb"] = ram_storage.map(lambda t: t[0])
    df["storage_gb"] = ram_storage.map(lambda t: t[1])
    df["screen_inch"] = full_text.map(parse_screen)
    df["model_code"] = df["name"].map(extract_model_code)
    is_apple = (df["brand"] == "Apple") & df["model_code"].isna()
    df.loc[is_apple, "model_code"] = [
        apple_key(r.name, r.cpu, r.ram_gb, r.storage_gb, r.screen_inch)
        for r in df[is_apple].itertuples()
    ]

    df = df.drop_duplicates(subset=["source", "external_id"], keep="first")
    return df.drop(columns="specs_text").reset_index(drop=True)


def specs_from_name(name: str) -> dict:
    """Dùng khi người dùng nhập tay một sản phẩm."""
    ram, storage = parse_ram_storage(name)
    return {"cpu": parse_cpu(name), "ram_gb": ram, "storage_gb": storage,
            "screen_inch": parse_screen(name), "model_code": extract_model_code(name)}
