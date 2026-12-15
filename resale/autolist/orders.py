"""주문 관리표(주문관리.xlsx). 세 흐름이 같은 표를 쓴다.

한 줄 = 해외 주문의 상품 하나. 지니 님이 직접 채우는 칸은 '도착'(O 표시)과,
필요하면 '국내 주문번호'·'송장번호'뿐이고 나머지는 프로그램이 채운다.
"""
from __future__ import annotations

import shutil
from datetime import datetime
from pathlib import Path

SHEET = "주문"
HEADERS = ["마켓", "나라", "주문번호", "주문일", "발송 기한", "sku", "상품명", "옵션", "수량", "판매 금액", "통화",
           "국내 구매 링크", "국내 사이트", "국내 주문 상태", "국내 주문번호", "도착", "송장번호", "발송 처리",
           "구매확정", "메모", "마켓 품목번호"]
KEY = ("마켓", "주문번호", "sku")
ARRIVED = {"o", "○", "◯", "y", "yes", "1", "도착", "v", "✓", "✔"}


def site_of(url: str) -> str:
    from .registry import source_of
    return source_of(url)


def is_arrived(row: dict) -> bool:
    return str(row.get("도착") or "").strip().lower() in ARRIVED


def _g(d: dict, *names, default=""):
    """큐텐 응답은 대소문자가 섞여 있어 이름을 여러 개로 찾는다."""
    low = {k.lower(): v for k, v in d.items()}
    for n in names:
        v = low.get(n.lower())
        if v not in (None, ""):
            return v
    return default


def _ts(sec) -> str:
    try:
        return datetime.fromtimestamp(int(sec)).strftime("%Y-%m-%d %H:%M")
    except (TypeError, ValueError):
        return ""


def from_shopee(order: dict, region: str) -> list[dict]:
    rows = []
    for it in order.get("item_list") or []:
        rows.append({
            "마켓": "쇼피", "나라": region, "주문번호": order.get("order_sn", ""),
            "주문일": _ts(order.get("create_time")), "발송 기한": _ts(order.get("ship_by_date")),
            "sku": it.get("model_sku") or it.get("item_sku") or "", "상품명": it.get("item_name", ""),
            "옵션": it.get("model_name", ""), "수량": int(it.get("model_quantity_purchased") or 1),
            "판매 금액": it.get("model_discounted_price") or it.get("model_original_price") or "",
            "통화": order.get("currency", ""),
        })
    return rows


def from_qoo10(r: dict) -> dict:
    return {
        "마켓": "큐텐", "나라": "JP", "주문번호": str(_g(r, "orderNo", "OrderNo")),
        "주문일": str(_g(r, "orderDate", "OrderDate"))[:16], "발송 기한": str(_g(r, "EstShippingDate", "estShippingDate"))[:10],
        "sku": str(_g(r, "sellerItemCode", "SellerItemCode", "SellerCode")),
        "상품명": str(_g(r, "itemTitle", "ItemTitle")), "옵션": str(_g(r, "option", "Option", "OptionCode")),
        "수량": int(_g(r, "orderQty", "OrderQty", "qty", default=1) or 1),
        "판매 금액": _g(r, "total", "orderPrice", "OrderPrice"), "통화": "JPY",
        "송장번호": str(_g(r, "TrackingNo", "trackingNo")),
    }


def from_amazon(order: dict, items: list[dict]) -> list[dict]:
    rows = []
    for it in items:
        price = (it.get("ItemPrice") or {})
        rows.append({
            "마켓": "아마존", "나라": "US", "주문번호": order.get("AmazonOrderId", ""),
            "주문일": str(order.get("PurchaseDate", ""))[:16].replace("T", " "),
            "발송 기한": str(order.get("LatestShipDate", ""))[:10],
            "sku": it.get("SellerSKU", ""), "상품명": it.get("Title", ""), "옵션": "",
            "수량": int(it.get("QuantityOrdered") or 1), "판매 금액": price.get("Amount", ""),
            "통화": price.get("CurrencyCode", "USD"), "마켓 품목번호": str(it.get("OrderItemId", "")),
        })
    return rows


def attach_sources(rows: list[dict], products) -> None:
    """sku 로 상품목록의 국내 구매 링크를 붙인다."""
    by_sku = {p.sku: p for p in products}
    for r in rows:
        p = by_sku.get(r.get("sku"))
        if p and not r.get("국내 구매 링크"):
            r["국내 구매 링크"] = p.source_url
        r["국내 사이트"] = r.get("국내 사이트") or site_of(r.get("국내 구매 링크", ""))
        if not r.get("국내 구매 링크"):
            r["메모"] = (r.get("메모") or "") or "상품목록에 없는 sku — 국내 구매 링크를 직접 넣어 주세요"


def load(path) -> list[dict]:
    path = Path(path)
    if not path.exists():
        return []
    from openpyxl import load_workbook
    ws = load_workbook(path)[SHEET]
    head = [c.value for c in ws[1]]
    out = []
    for row in ws.iter_rows(min_row=2, values_only=True):
        if not any(v not in (None, "") for v in row):
            continue
        out.append({h: ("" if v is None else v) for h, v in zip(head, row) if h})
    return out


def save(path, rows: list[dict]) -> None:
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill
    path = Path(path)
    if path.exists():
        bk = path.parent / "backup"
        bk.mkdir(exist_ok=True)
        shutil.copy2(path, bk / f"{path.stem}_{datetime.now():%Y%m%d_%H%M%S}{path.suffix}")
    wb = Workbook()
    ws = wb.active
    ws.title = SHEET
    ws.append(HEADERS)
    for c in ws[1]:
        c.font = Font(bold=True)
    fill = PatternFill("solid", fgColor="FFF2CC")  # 지니 님이 채우는 칸
    for r in rows:
        ws.append([r.get(h, "") for h in HEADERS])
    for name in ("도착", "국내 주문번호", "송장번호"):
        col = HEADERS.index(name) + 1
        for i in range(1, ws.max_row + 1):
            ws.cell(i, col).fill = fill
    widths = {"상품명": 40, "국내 구매 링크": 30, "메모": 40, "주문번호": 18}
    for i, h in enumerate(HEADERS, 1):
        ws.column_dimensions[ws.cell(1, i).column_letter].width = widths.get(h, 12)
    ws.freeze_panes = "A2"
    wb.save(path)


def key(r: dict) -> tuple:
    return tuple(str(r.get(k, "")) for k in KEY)


def merge(existing: list[dict], new: list[dict]) -> tuple[list[dict], list[dict]]:
    """새 주문만 덧붙인다(이미 있는 줄은 지니 님이 적은 값을 그대로 둔다)."""
    seen = {key(r) for r in existing}
    added = [r for r in new if key(r) not in seen]
    return existing + added, added
