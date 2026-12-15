"""바꿔 끼울 수 있는 부분의 목록.

- 소싱처(SOURCES): 상품 정보를 읽고, 주문(장바구니)·구매확정을 하는 곳. 지금은 쿠팡·네이버.
  나중에 중국 → 한국 구매대행을 하면 타오바오·1688, 미국 → 한국이면 아마존을 여기에 추가한다
  (주소 패턴, 장바구니·주문 목록 주소, 통화).
- 판매처(MARKETS): 상품을 올리고 주문을 받는 곳. 지금은 큐텐 재팬·쇼피.
  나중에 쿠팡 윙·스마트스토어를 판매처로 추가한다.
- 통화·환율: 엑셀 '설정' 시트의 마켓별 칸(통화·환율·수수료·배송비)에서 바꾼다.
  소싱처 통화가 원화가 아니면 source.currency 와 settings.json 의 source_rates 로 원화로 바꿔 계산한다.
"""
from __future__ import annotations

SOURCES = {
    "쿠팡": {"match": ("coupang.com",), "currency": "KRW",
           "cart": "https://cart.coupang.com/cartView.pang",
           "orders": "https://mc.coupang.com/ssr/desktop/order/list"},
    "네이버": {"match": ("naver.com", "naver.me"), "currency": "KRW",
            "cart": "https://shopping.naver.com/cart",
            "orders": "https://order.pay.naver.com/home"},
    # 나중에 추가할 예 (주소·통화만 넣으면 수집·주문 흐름이 같은 방식으로 돈다):
    # "타오바오": {"match": ("taobao.com",), "currency": "CNY", "cart": "https://cart.taobao.com/cart.htm", "orders": "..."},
    # "1688": {"match": ("1688.com",), "currency": "CNY", "cart": "...", "orders": "..."},
    # "아마존": {"match": ("amazon.com",), "currency": "USD", "cart": "https://www.amazon.com/gp/cart/view.html",
    #          "orders": "https://www.amazon.com/gp/css/order-history"},
}

MARKETS = {
    "qoo10": {"name": "큐텐", "country": "JP"},
    "shopee": {"name": "쇼피", "country": "SG"},
    "amazon": {"name": "아마존", "country": "US"},
    # 예) "coupang_wing": {"name": "쿠팡", "country": "KR"},
}


def source_of(url: str) -> str:
    u = (url or "").lower()
    for name, s in SOURCES.items():
        if any(m in u for m in s["match"]):
            return name
    return ""


def to_krw(amount: float, currency: str, rates: dict | None = None) -> float:
    """소싱처 가격을 원화로. 원화면 그대로."""
    if not currency or currency.upper() == "KRW":
        return float(amount)
    rate = (rates or {}).get(currency.upper())
    if not rate:
        raise ValueError(f"{currency} 환율이 없어요 (settings.json 의 source_rates)")
    return float(amount) * float(rate)
