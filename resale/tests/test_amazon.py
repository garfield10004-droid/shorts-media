import copy
import json

from autolist import amazon as az
from autolist import catalog, flows, settings
from autolist import orders as om
from autolist import uploader
from autolist.pricing import compute
from helpers import FakeSession, Resp, make_price_book

TOKEN = Resp({"access_token": "Atza|x", "expires_in": 3600})


def client(routes):
    s = FakeSession({"auth/o2/token": TOKEN, **routes})
    return az.AmazonClient("cid", "sec", "ref", "SELLER1", session=s, clock=lambda: 1000), s


def test_token_is_cached_and_sent_as_header():
    c, s = client({"/orders/v0/orders/A1/orderItems": Resp({"payload": {"OrderItems": [{"OrderItemId": "9"}]}})})
    c.order_items("A1")
    c.order_items("A1")
    assert sum(1 for x in s.calls if "auth/o2/token" in x[1]) == 1
    assert s.calls[-1][-1]["x-amz-access-token"] == "Atza|x"


def test_put_offer_path_and_body():
    c, s = client({"/listings/2021-08-01/items/": Resp({"status": "ACCEPTED", "issues": []})})
    p = catalog.Product(sku="K001", name_ko="토너", price_krw=19900, weight_g=320, asin="B0TEST")
    body = az.build_offer(p, 33.9, settings.DEFAULTS["amazon"], az.US)
    assert c.put_offer("K001", body)["status"] == "ACCEPTED"
    method, url, params, data, headers = s.calls[-1]
    assert method == "PUT" and url.endswith("/items/SELLER1/K001") and params["marketplaceIds"] == az.US
    sent = json.loads(data)
    assert sent["requirements"] == "LISTING_OFFER_ONLY"
    assert sent["attributes"]["merchant_suggested_asin"][0]["value"] == "B0TEST"


def test_orders_follow_next_token():
    c, s = client({"/orders/v0/orders": [
        Resp({"payload": {"Orders": [{"AmazonOrderId": "A1"}], "NextToken": "n"}}),
        Resp({"payload": {"Orders": [{"AmazonOrderId": "A2"}]}}),
    ]})
    assert [o["AmazonOrderId"] for o in c.orders("2026-12-08T00:00:00Z")] == ["A1", "A2"]
    assert s.calls[-1][2]["NextToken"] == "n"


def test_confirm_shipment_accepts_empty_204():
    c, s = client({"shipmentConfirmation": Resp(None, status=204)})
    c.confirm_shipment("A1", [{"orderItemId": "9", "quantity": 1}], "Other", "Korea Post", "EE1KR", "K-Packet")
    sent = json.loads(s.calls[-1][3])
    assert sent["packageDetail"]["trackingNumber"] == "EE1KR"
    assert sent["packageDetail"]["orderItems"] == [{"orderItemId": "9", "quantity": 1}]


def test_upload_dry_run_writes_amazon_offer(tmp_path):
    book = make_price_book(tmp_path / "p.xlsx", [
        ("K001", "아누아 토너", "Anua Toner", "", "화장품", "https://www.coupang.com/vp/products/1", 19900, 320, "",
         "Y", "Y"),
    ])
    catalog.write_column(book, "asin", {"K001": "B0TEST"})
    prods = catalog.load_products(book)
    assert prods[0].asin == "B0TEST"
    cfg = copy.deepcopy(settings.DEFAULTS)
    cfg["amazon"]["seller_id"] = "SELLER1"
    pricing = catalog.load_pricing(book)
    uploader.run(prods, pricing, cfg, markets=("amazon",), live=False, state_path=tmp_path / "s.json",
                 out_dir=tmp_path, sleep=lambda s: None)
    out = json.loads(next(tmp_path.glob("dryrun_*/amazon_K001.json")).read_text(encoding="utf-8"))
    want = compute("amazon", 19900, 320, pricing, None, None).price
    assert out["problems"] == [] and out["price_usd"] == want


class FakeAmazon:
    def __init__(self):
        self.sent = []

    def confirm_shipment(self, order_id, items, code, name, tn, method):
        self.sent.append((order_id, items, tn))


def test_amazon_order_ships_with_tracking_number(tmp_path):
    sample = tmp_path / "o.json"
    sample.write_text(json.dumps({"amazon": [{
        "AmazonOrderId": "111-1", "PurchaseDate": "2026-12-15T01:00:00Z", "LatestShipDate": "2026-12-18T00:00:00Z",
        "OrderItems": [{"OrderItemId": "OI9", "SellerSKU": "K001", "Title": "Anua", "QuantityOrdered": 2,
                        "ItemPrice": {"Amount": "67.80", "CurrencyCode": "USD"}}]}]}), encoding="utf-8")
    rows = flows.load_sample_orders(sample)
    assert rows[0]["마켓"] == "아마존" and rows[0]["마켓 품목번호"] == "OI9"
    of = tmp_path / "주문관리.xlsx"
    om.save(of, rows)
    rows = om.load(of)
    rows[0]["도착"] = "O"
    om.save(of, rows)
    a = FakeAmazon()
    flows.ship_arrived(of, settings.DEFAULTS, amazon_client=a, live=True, log=lambda *_: None)
    assert a.sent == []                       # 송장번호 없으면 보내지 않음
    assert "송장번호 필요" in om.load(of)[0]["메모"]
    rows = om.load(of)
    rows[0]["송장번호"] = "EE1KR"
    om.save(of, rows)
    flows.ship_arrived(of, settings.DEFAULTS, amazon_client=a, live=True, log=lambda *_: None)
    assert a.sent == [("111-1", [{"orderItemId": "OI9", "quantity": 2}], "EE1KR")]
