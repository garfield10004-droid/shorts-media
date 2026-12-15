import copy
import json

from autolist import catalog, flows, orders as om, settings
from autolist.domestic import FakeBuyer
from helpers import make_price_book

LINK = "https://www.coupang.com/vp/products/42"


def cfg_with_shop():
    cfg = copy.deepcopy(settings.DEFAULTS)
    cfg["shopee"]["regions"]["SG"]["shop_id"] = "77"
    return cfg


def test_register_collects_and_dry_runs_only_new(tmp_path):
    f = make_price_book(tmp_path / "p.xlsx")
    info = {"name": "허니버터아몬드 210g", "price": 8900, "images": ["https://img/1.jpg"], "brand": "길림양행",
            "option_name": "", "option_values": [], "ship": None, "source": "쿠팡", "url": LINK}
    out = tmp_path / "out"
    res = flows.register(f, [LINK], settings.DEFAULTS, fetch=lambda u: "", parse=lambda u, h: dict(info),
                         uploader_kw={"out_dir": out, "state_path": tmp_path / "s.json"}, log=lambda *_: None)
    prods = catalog.load_products(f)
    assert [p.sku for p in prods] == ["K001"] and prods[0].category == "식품"
    assert "큐텐 시험" in res["K001"] and "쇼피 시험" in res["K001"]
    dry = next(out.glob("dryrun_*"))
    assert json.loads((dry / "qoo10_K001.json").read_text())["price_jpy"] > 0
    # 같은 링크를 다시 주면 새로 수집하지 않는다
    flows.register(f, [LINK], settings.DEFAULTS, fetch=lambda u: "", parse=lambda u, h: dict(info),
                   uploader_kw={"out_dir": out, "state_path": tmp_path / "s.json"}, log=lambda *_: None)
    assert len(catalog.load_products(f)) == 1


SAMPLE = {
    "qoo10": [{"OrderNo": "Q1", "SellerItemCode": "K001", "ItemTitle": "トナー", "OrderQty": 2}],
    "shopee": {"SG": [{"order_sn": "S1", "currency": "SGD", "create_time": 1765800000, "item_list": [
        {"item_name": "Toner", "model_sku": "K001", "model_quantity_purchased": 1, "model_discounted_price": 36.9},
        {"item_name": "Serum", "item_sku": "K002", "model_quantity_purchased": 1}]}]},
}


def _setup_orders(tmp_path):
    prod = make_price_book(tmp_path / "p.xlsx", [
        ("K001", "아누아 토너", "", "", "화장품", LINK, 19900, 320, "", "Y", "Y"),
        ("K002", "토리든 세럼", "", "", "화장품", "https://smartstore.naver.com/a/products/9", 14800, 110, "", "Y", "Y"),
    ])
    sample = tmp_path / "orders.json"
    sample.write_text(json.dumps(SAMPLE), encoding="utf-8")
    return prod, flows.load_sample_orders(sample)


def test_process_orders_fills_carts_and_never_pays(tmp_path):
    prod, new = _setup_orders(tmp_path)
    of = tmp_path / "주문관리.xlsx"
    b = FakeBuyer()
    rows = flows.process_orders(of, prod, settings.DEFAULTS, new_rows=new, buyer=b, live=True, log=lambda *_: None)
    assert len(rows) == 3
    assert {r["국내 사이트"] for r in rows} == {"쿠팡", "네이버"}
    assert [x[0] for x in b.log].count("cart") == 3
    assert ("cart", LINK, 2, "") in b.log
    assert all(x[0] in ("cart", "open_cart") for x in b.log)   # 결제 같은 동작은 없음
    # 다시 돌려도 이미 담은 주문은 또 담지 않는다
    b2 = FakeBuyer()
    flows.process_orders(of, prod, settings.DEFAULTS, new_rows=new, buyer=b2, live=True, log=lambda *_: None)
    assert not b2.log
    assert len(om.load(of)) == 3


class FakeQoo10:
    def __init__(self):
        self.sent = []

    def set_sending_info(self, no, corp, tn):
        self.sent.append((no, corp, tn))


class FakeShopee:
    def __init__(self):
        self.shipped = []

    def ship_order(self, shop, sn):
        self.shipped.append((shop, sn))

    def tracking_number(self, shop, sn):
        return "SPX1"

    def shipping_label(self, shop, sn, tn):
        return b"%PDF"


def test_ship_arrived_ships_full_orders_and_confirms(tmp_path):
    prod, new = _setup_orders(tmp_path)
    of = tmp_path / "주문관리.xlsx"
    flows.process_orders(of, prod, settings.DEFAULTS, new_rows=new, live=False, log=lambda *_: None)
    rows = om.load(of)
    for r in rows:
        if r["주문번호"] == "Q1":
            r["도착"], r["송장번호"] = "O", "QX9"
        if r["sku"] == "K001" and r["주문번호"] == "S1":
            r["도착"] = "O"          # 쇼피 주문의 두 번째 상품은 아직 안 옴
    om.save(of, rows)
    q, s, b = FakeQoo10(), FakeShopee(), FakeBuyer()
    labels = tmp_path / "labels"
    flows.ship_arrived(of, cfg_with_shop(), qoo10_client=q, shopee_client=s, buyer=b, live=True,
                       label_dir=labels, log=lambda *_: None, sleep=lambda s: None)
    assert q.sent == [("Q1", "Qxpress", "QX9")]
    assert s.shipped == []                       # 같은 주문 상품이 다 와야 발송
    assert sum(1 for x in b.log if x[0] == "confirm") == 2   # 도착한 것은 구매확정
    # 나머지 상품도 도착하면 쇼피 발송 + 송장 PDF
    rows = om.load(of)
    for r in rows:
        if r["주문번호"] == "S1":
            r["도착"] = "O"
    om.save(of, rows)
    flows.ship_arrived(of, cfg_with_shop(), qoo10_client=q, shopee_client=s, buyer=FakeBuyer(), live=True,
                       label_dir=labels, log=lambda *_: None, sleep=lambda s: None)
    assert s.shipped == [("77", "S1")]
    assert (labels / "쇼피_S1.pdf").read_bytes() == b"%PDF"
    assert len(q.sent) == 1                       # 이미 발송한 큐텐 주문은 다시 안 보냄
    done = [r for r in om.load(of) if r["주문번호"] == "S1"]
    assert all(r["발송 처리"].startswith("완료") and r["송장번호"] == "SPX1" for r in done)


def test_qoo10_without_tracking_number_is_flagged(tmp_path):
    prod, new = _setup_orders(tmp_path)
    of = tmp_path / "주문관리.xlsx"
    flows.process_orders(of, prod, settings.DEFAULTS, new_rows=new[:1], live=False, log=lambda *_: None)
    rows = om.load(of)
    rows[0]["도착"] = "o"
    om.save(of, rows)
    q = FakeQoo10()
    flows.ship_arrived(of, settings.DEFAULTS, qoo10_client=q, live=True, log=lambda *_: None)
    assert not q.sent and "송장번호 필요" in om.load(of)[0]["메모"]


def test_dry_run_changes_nothing(tmp_path):
    prod, new = _setup_orders(tmp_path)
    of = tmp_path / "주문관리.xlsx"
    flows.process_orders(of, prod, settings.DEFAULTS, new_rows=new, live=False, log=lambda *_: None)
    rows = om.load(of)
    for r in rows:
        r["도착"] = "O"
    om.save(of, rows)
    before = om.load(of)
    flows.ship_arrived(of, cfg_with_shop(), live=False, log=lambda *_: None)
    assert om.load(of) == before
