from autolist import catalog
from autolist.pricing import DEFAULT, compute
from helpers import make_price_book


def test_sheet_settings_match_spreadsheet_prices(tmp_path):
    pc = catalog.load_pricing(make_price_book(tmp_path / "p.xlsx"))
    assert pc.default_margin == 0.3 and pc.packing_krw == 1800 and pc.domestic_flag == 0
    # 가격표 시트 C01(아누아 토너 19,900원·320g)의 엑셀 계산값
    assert compute("qoo10", 19900, 320, pc).price == 4980
    assert compute("shopee", 19900, 320, pc).price == 36.9
    assert compute("amazon", 19900, 320, pc).price == 33.9
    # 국내 배송비 스위치가 0이면 국내 배송비를 넣지 않는다
    assert compute("qoo10", 19900, 320, pc, domestic_ship_krw=3000).price == 4980


def test_default_margin_is_30_and_profit_positive():
    r = compute("shopee", 10000, 200, DEFAULT)
    assert r.margin == 0.3 and r.profit_krw > 0
    assert round(r.profit_krw / r.cost_krw, 2) >= 0.3
