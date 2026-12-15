"""상품 목록 엑셀(해외리셀_등록가격표.xlsx) 읽기·쓰기.

- `설정` 시트: 마켓별 환율·수수료·배송비 → PricingConfig
- `상품목록` 시트: 프로그램 입력 (머리글 이름으로 열을 찾음, 순서가 바뀌어도 됨)
- `가격표` 시트: 같은 ID 행에서 국내 배송비·마진율 직접 입력값을 보충
CSV(같은 머리글)도 읽을 수 있다.
"""
from __future__ import annotations

import copy
import csv
import shutil
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from .pricing import DEFAULT, MARKET_COL, MarketPricing, PricingConfig

LIST_SHEET = "상품목록"
PRICE_SHEET = "가격표"
SETTINGS_SHEET = "설정"

# 머리글 → 필드 (머리글은 앞부분만 맞으면 됨)
HEADERS = {
    "sku": "sku",
    "상품명(한국어)": "name_ko",
    "등록 제목(영어)": "title_en",
    "등록 제목(일본어)": "title_ja",
    "용량·구성": "spec",
    "분류": "category",
    "브랜드": "brand",
    "국내 구매처": "source",
    "국내 구매 링크": "source_url",
    "국내가(원)": "price_krw",
    "무게(g)": "weight_g",
    "대표 사진 링크": "main_image",
    "추가 사진 링크": "extra_images",
    "옵션 이름": "option_name",
    "옵션 값": "option_values",
    "재고 수량": "stock",
    "큐텐 올리기": "up_qoo10",
    "쇼피 올리기": "up_shopee",
    "아마존 올리기": "up_amazon",
    "아마존 ASIN": "asin",
    "등록 결과": "result",
    "국내 배송비(원)": "domestic_ship",
    "마진율 직접 입력": "margin",
    "수집 메모": "memo",
}
# 수집기가 새로 붙이는 열(없으면 끝에 추가)
EXTRA_HEADERS = ["국내 배송비(원)", "마진율 직접 입력", "수집 메모", "아마존 ASIN"]


@dataclass
class Product:
    sku: str
    name_ko: str = ""
    title_en: str = ""
    title_ja: str = ""
    spec: str = ""
    category: str = ""
    brand: str = ""
    source: str = ""
    source_url: str = ""
    price_krw: float | None = None
    weight_g: float | None = None
    main_image: str = ""
    extra_images: list = field(default_factory=list)
    option_name: str = ""
    option_values: list = field(default_factory=list)
    stock: int = 10
    upload: dict = field(default_factory=lambda: {"qoo10": True, "shopee": True, "amazon": True})
    result: str = ""
    domestic_ship: float | None = None
    margin: float | None = None
    memo: str = ""
    asin: str = ""                 # 아마존 기존 상품 번호 (amazon-find 로 찾기)
    row: int | None = None

    @property
    def images(self) -> list:
        return [u for u in [self.main_image, *self.extra_images] if u]


def _s(v) -> str:
    if v is None:
        return ""
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    return str(v).strip()


def _num(v):
    if v in (None, ""):
        return None
    if isinstance(v, (int, float)):
        return float(v)
    t = str(v).replace(",", "").replace("원", "").strip()
    if t.startswith("="):
        return None
    try:
        return float(t)
    except ValueError:
        return None


def _yn(v, default=False) -> bool:
    t = _s(v).upper()
    if not t:
        return default
    return t in ("Y", "YES", "O", "1", "TRUE", "예")


def _split(v) -> list:
    return [x.strip() for x in _s(v).split("|") if x.strip()]


def _header_map(cells) -> dict:
    out = {}
    for idx, h in enumerate(cells):
        h = _s(h)
        for key, fld in HEADERS.items():
            if h.startswith(key) and fld not in out:
                out[fld] = idx
                break
    return out


def _row_to_product(vals, hmap) -> Product | None:
    def g(f):
        i = hmap.get(f)
        return vals[i] if i is not None and i < len(vals) else None

    sku = _s(g("sku"))
    if not sku or sku.startswith("-"):
        return None
    stock = _num(g("stock"))
    return Product(
        sku=sku, name_ko=_s(g("name_ko")), title_en=_s(g("title_en")), title_ja=_s(g("title_ja")),
        spec=_s(g("spec")), category=_s(g("category")), brand=_s(g("brand")), source=_s(g("source")),
        source_url=_s(g("source_url")), price_krw=_num(g("price_krw")), weight_g=_num(g("weight_g")),
        main_image=_s(g("main_image")), extra_images=_split(g("extra_images")),
        option_name=_s(g("option_name")), option_values=_split(g("option_values")),
        stock=int(stock) if stock is not None else 10,
        upload={"qoo10": _yn(g("up_qoo10"), True), "shopee": _yn(g("up_shopee"), True),
                "amazon": _yn(g("up_amazon"), True)},
        result=_s(g("result")), domestic_ship=_num(g("domestic_ship")), margin=_num(g("margin")),
        memo=_s(g("memo")), asin=_s(g("asin")),
    )


# ---------------------------------------------------------------- 설정

def load_pricing(path: str | Path | None) -> PricingConfig:
    """엑셀 `설정` 시트에서 가격 설정을 읽는다. 시트가 없으면 기본값."""
    cfg = copy.deepcopy(DEFAULT)
    if not path or Path(path).suffix.lower() not in (".xlsx", ".xlsm"):
        return cfg
    import openpyxl
    wb = openpyxl.load_workbook(path, data_only=True)
    if SETTINGS_SHEET not in wb.sheetnames:
        return cfg
    ws = wb[SETTINGS_SHEET]
    rows = {_s(ws.cell(r, 1).value): r for r in range(1, ws.max_row + 1)}

    def find(prefix):
        for label, r in rows.items():
            if label.startswith(prefix):
                return r
        return None

    r_cur, r_rate, r_fee = find("통화"), find("환율"), find("판매 수수료율")
    r_fix, r_s1, r_s2, r_s3 = find("건당 고정비"), find("배송비 500g 이하"), find("배송비 500g~1kg"), find("배송비 1kg 초과")
    r_round, r_pack, r_margin, r_dom = find("등록가 올림"), (find("주문당 포장") or find("국내 포장")), find("기본 마진율"), find("국내 배송비")
    for market, col in MARKET_COL.items():
        c = ord(col) - ord("A") + 1
        old = cfg.markets[market]

        def val(r, default):
            if r is None:
                return default
            v = ws.cell(r, c).value
            return default if v in (None, "") else v

        cfg.markets[market] = MarketPricing(
            currency=_s(val(r_cur, old.currency)), rate=float(val(r_rate, old.rate)),
            fee=float(val(r_fee, old.fee)), fixed_krw=float(val(r_fix, old.fixed_krw)),
            ship=[[500, float(val(r_s1, old.ship[0][1]))], [1000, float(val(r_s2, old.ship[1][1]))],
                  [None, float(val(r_s3, old.ship[2][1]))]],
            round_unit=float(val(r_round, old.round_unit)),
        )
    if r_pack and ws.cell(r_pack, 2).value not in (None, ""):
        cfg.packing_krw = float(ws.cell(r_pack, 2).value)
    if r_margin and ws.cell(r_margin, 2).value not in (None, ""):
        cfg.default_margin = float(ws.cell(r_margin, 2).value)
    if r_dom and ws.cell(r_dom, 2).value not in (None, ""):
        if "반영" in _s(ws.cell(r_dom, 1).value):   # 0/1 스위치(시트 수식: 국내가 + 국내 배송비 × 스위치)
            cfg.domestic_flag = float(ws.cell(r_dom, 2).value)
        else:
            cfg.domestic_shipping_krw = float(ws.cell(r_dom, 2).value)
    return cfg


# ---------------------------------------------------------------- 상품

def load_products(path: str | Path) -> list[Product]:
    path = Path(path)
    if path.suffix.lower() == ".csv":
        with open(path, newline="", encoding="utf-8-sig") as f:
            rows = list(csv.reader(f))
        if not rows:
            return []
        hmap = _header_map(rows[0])
        out = []
        for i, vals in enumerate(rows[1:], start=2):
            p = _row_to_product(vals, hmap)
            if p:
                p.row = i
                out.append(p)
        return out

    import openpyxl
    wb = openpyxl.load_workbook(path, data_only=True)
    ws = wb[LIST_SHEET] if LIST_SHEET in wb.sheetnames else wb.active
    rows = list(ws.iter_rows(values_only=True))
    hmap = _header_map(rows[0])
    # 가격표 시트 보충값: ID → (국내가, 국내배송비, 무게, 마진율 직접)
    extra = {}
    if PRICE_SHEET in wb.sheetnames:
        pws = wb[PRICE_SHEET]
        prow = list(pws.iter_rows(values_only=True))
        ph = {_s(h): i for i, h in enumerate(prow[0])}
        for vals in prow[1:]:
            sid = _s(vals[0])
            if not sid:
                continue

            def pv(label):
                for h, i in ph.items():
                    if h.startswith(label):
                        return vals[i]
                return None
            extra[sid] = (_num(pv("국내가")), _num(pv("국내 배송비")), _num(pv("무게")), _num(pv("마진율 직접")))
    out = []
    for i, vals in enumerate(rows[1:], start=2):
        p = _row_to_product(list(vals), hmap)
        if not p:
            continue
        p.row = i
        if p.sku in extra:
            kp, ds, wg, mg = extra[p.sku]
            # 상품목록 칸이 수식이라 값이 비어 있으면(저장 후 재계산 안 됨) 가격표 값을 쓴다
            p.price_krw = p.price_krw if p.price_krw is not None else kp
            p.weight_g = p.weight_g if p.weight_g is not None else wg
            p.domestic_ship = p.domestic_ship if p.domestic_ship is not None else ds
            p.margin = p.margin if p.margin is not None else mg
        out.append(p)
    return out


def _backup(path: Path) -> Path:
    bdir = path.parent / "backup"
    bdir.mkdir(exist_ok=True)
    dst = bdir / f"{path.stem}_{datetime.now():%Y%m%d_%H%M%S}{path.suffix}"
    shutil.copy2(path, dst)
    return dst


def _ensure_headers(ws) -> dict:
    head = [c.value for c in ws[1]]
    for h in EXTRA_HEADERS:
        if not any(_s(x).startswith(h) for x in head):
            ws.cell(1, len(head) + 1, h)
            head.append(h)
    return _header_map(head)


def write_results(path: str | Path, results: dict) -> None:
    """등록 결과 칸에 상품번호·오류를 적는다. 저장 전에 backup/ 에 원본 복사."""
    path = Path(path)
    if not results:
        return
    if path.suffix.lower() == ".csv":
        with open(path, newline="", encoding="utf-8-sig") as f:
            rows = list(csv.reader(f))
        hmap = _header_map(rows[0])
        if "result" not in hmap:
            rows[0].append("등록 결과(프로그램이 적음)")
            hmap["result"] = len(rows[0]) - 1
        for r in rows[1:]:
            if r and r[0] in results:
                while len(r) <= hmap["result"]:
                    r.append("")
                r[hmap["result"]] = results[r[0]]
        _backup(path)
        with open(path, "w", newline="", encoding="utf-8-sig") as f:
            csv.writer(f).writerows(rows)
        return
    import openpyxl
    _backup(path)
    wb = openpyxl.load_workbook(path)
    ws = wb[LIST_SHEET] if LIST_SHEET in wb.sheetnames else wb.active
    hmap = _header_map([c.value for c in ws[1]])
    col = hmap.get("result")
    if col is None:
        col = ws.max_column
        ws.cell(1, col + 1, "등록 결과(프로그램이 적음)")
    for r in range(2, ws.max_row + 1):
        sku = _s(ws.cell(r, hmap["sku"] + 1).value)
        if sku in results:
            ws.cell(r, col + 1, results[sku])
    wb.save(path)


def write_column(path: str | Path, field_name: str, values: dict) -> None:
    """sku → 값을 상품목록의 한 칸(예: asin)에 적는다. 칸이 없으면 만든다."""
    import openpyxl
    path = Path(path)
    _backup(path)
    wb = openpyxl.load_workbook(path)
    ws = wb[LIST_SHEET] if LIST_SHEET in wb.sheetnames else wb.active
    hmap = _ensure_headers(ws)
    col = hmap[field_name] + 1
    for r in range(2, ws.max_row + 1):
        sku = _s(ws.cell(r, hmap["sku"] + 1).value)
        if sku in values:
            ws.cell(r, col, values[sku])
    wb.save(path)


def next_sku(existing: list[str], prefix: str = "K") -> str:
    nums = [int(s[len(prefix):]) for s in existing if s.startswith(prefix) and s[len(prefix):].isdigit()]
    return f"{prefix}{(max(nums) + 1) if nums else 1:03d}"


def append_products(path: str | Path, products: list[Product]) -> None:
    """수집한 상품을 상품목록 마지막 상품 아래에 끼워 넣는다(안내문 줄은 아래로 밀림)."""
    path = Path(path)
    import openpyxl
    if path.exists():
        _backup(path)
        wb = openpyxl.load_workbook(path)
        ws = wb[LIST_SHEET] if LIST_SHEET in wb.sheetnames else wb.create_sheet(LIST_SHEET)
    else:
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = LIST_SHEET
    if ws.max_row == 1 and ws.cell(1, 1).value is None:
        heads = ["sku", "상품명(한국어)", "등록 제목(영어)", "등록 제목(일본어)", "용량·구성", "분류", "브랜드",
                 "국내 구매처", "국내 구매 링크", "국내가(원)", "무게(g)", "대표 사진 링크", "추가 사진 링크(| 로 구분)",
                 "옵션 이름", "옵션 값(| 로 구분)", "재고 수량", "큐텐 등록가(엔)", "쇼피 등록가(SGD)", "아마존 등록가(USD)",
                 "큐텐 올리기(Y/N)", "쇼피 올리기(Y/N)", "아마존 올리기(Y/N)", "등록 결과(프로그램이 적음)"]
        for i, h in enumerate(heads, start=1):
            ws.cell(1, i, h)
    hmap = _ensure_headers(ws)
    last = 1
    for r in range(2, ws.max_row + 1):
        v = _s(ws.cell(r, hmap["sku"] + 1).value)
        if v and not v.startswith("-"):
            last = r
    ws.insert_rows(last + 1, amount=len(products))
    for k, p in enumerate(products):
        r = last + 1 + k
        vals = {
            "sku": p.sku, "name_ko": p.name_ko, "title_en": p.title_en, "title_ja": p.title_ja, "spec": p.spec,
            "category": p.category, "brand": p.brand, "source": p.source, "source_url": p.source_url,
            "price_krw": p.price_krw, "weight_g": p.weight_g, "main_image": p.main_image,
            "extra_images": "|".join(p.extra_images), "option_name": p.option_name,
            "option_values": "|".join(p.option_values), "stock": p.stock,
            "up_qoo10": "Y" if p.upload.get("qoo10") else "N", "up_shopee": "Y" if p.upload.get("shopee") else "N",
            "up_amazon": "Y" if p.upload.get("amazon") else "N", "domestic_ship": p.domestic_ship,
            "margin": p.margin, "memo": p.memo, "asin": p.asin,
        }
        for fld, v in vals.items():
            if fld in hmap and v not in (None, ""):
                ws.cell(r, hmap[fld] + 1, v)
    wb.save(path)
