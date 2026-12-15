"""등록가 계산식.

원가   = 국내가 + 국내 배송비 + 포장·집하지 발송비 + 마켓 배송비(무게별) + 건당 고정비
등록가 = 원가 × (1 + 마진율) ÷ (1 − 판매 수수료율) ÷ 환율  → 올림 단위로 올림
이익   = 등록가 × 환율 × (1 − 판매 수수료율) − 원가

경쟁가에 맞추지 않고 이 가격으로 등록해 두고 기다리는 방식(지니 님 방식).
엑셀 `설정` 시트의 수식과 같은 계산을 한다.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal, ROUND_CEILING

MARKETS = ("qoo10", "shopee", "amazon")
MARKET_COL = {"qoo10": "B", "shopee": "C", "amazon": "D"}  # 설정 시트 열


@dataclass
class MarketPricing:
    currency: str
    rate: float              # 현지 1단위 = 원
    fee: float               # 판매 수수료율 (0.12 = 12%)
    fixed_krw: float = 0     # 건당 고정비(원)
    ship: list = field(default_factory=lambda: [[500, 0], [1000, 0], [None, 0]])  # [무게 상한 g, 원]
    round_unit: float = 1    # 올림 단위 (큐텐 10엔, 쇼피 0.1)

    def shipping(self, weight_g: float) -> float:
        for limit, cost in self.ship:
            if limit is None or weight_g <= limit:
                return cost
        return self.ship[-1][1]


@dataclass
class PricingConfig:
    markets: dict                     # 이름 → MarketPricing
    packing_krw: float = 1500         # 국내 포장·집하지 발송비(원/개)
    default_margin: float = 0.3           # 환율 변동 대비 30% (지니 님 12/15)
    domestic_shipping_krw: float = 0  # 쿠팡·네이버 구매는 국내 배송비 0 (지니 님 12/15)
    domestic_flag: float = 1          # 설정 시트 '국내 배송비 반영'(0=안 넣음, 1=넣음)


DEFAULT = PricingConfig(markets={
    "qoo10": MarketPricing("JPY", 8.2222, 0.12, 0, [[500, 4500], [1000, 6000], [None, 8500]], 10),
    "shopee": MarketPricing("SGD", 1026.44, 0.15, 0, [[500, 3000], [1000, 4500], [None, 6500]], 0.1),
    "amazon": MarketPricing("USD", 1327.7, 0.15, 4650, [[500, 3000], [1000, 5000], [None, 8000]], 0.1),
})


@dataclass
class PriceResult:
    market: str
    currency: str
    cost_krw: float
    price: float      # 등록가(현지 통화)
    profit_krw: float
    margin: float


def _ceil_to(value: Decimal, unit: Decimal) -> Decimal:
    if unit <= 0:
        return value
    return (value / unit).to_integral_value(rounding=ROUND_CEILING) * unit


def compute(market: str, price_krw: float, weight_g: float, cfg: PricingConfig = DEFAULT,
            margin: float | None = None, domestic_ship_krw: float | None = None) -> PriceResult:
    m = cfg.markets[market]
    margin = cfg.default_margin if margin in (None, "") else float(margin)
    dom = cfg.domestic_shipping_krw if domestic_ship_krw in (None, "") else float(domestic_ship_krw)
    dom = dom * float(cfg.domestic_flag)
    cost = (Decimal(str(price_krw)) + Decimal(str(dom)) + Decimal(str(cfg.packing_krw))
            + Decimal(str(m.shipping(float(weight_g or 0)))) + Decimal(str(m.fixed_krw)))
    raw = cost * (1 + Decimal(str(margin))) / (1 - Decimal(str(m.fee))) / Decimal(str(m.rate))
    # 부동소수 찌꺼기(4300.0000001 같은 것) 때문에 한 단위 더 올라가지 않도록 살짝 깎고 올림
    raw = raw.quantize(Decimal("0.000001"))
    price = _ceil_to(raw, Decimal(str(m.round_unit)))
    profit = price * Decimal(str(m.rate)) * (1 - Decimal(str(m.fee))) - cost
    unit = Decimal(str(m.round_unit))
    places = max(0, -unit.normalize().as_tuple().exponent)
    return PriceResult(market, m.currency, float(cost), round(float(price), places), float(profit), margin)
