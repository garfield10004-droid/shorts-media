import hashlib
import hmac

from autolist.qoo10 import Qoo10Client
from autolist.shopee import ShopeeClient
from helpers import FakeSession, Resp


def test_qoo10_orders_and_sending_info():
    s = FakeSession({
        "GetShippingInfo_v3": Resp({"ResultCode": 0, "ResultObject": [{"OrderNo": 111, "SellerItemCode": "K001"}]}),
        "SetSendingInfo": Resp({"ResultCode": 0}),
    })
    c = Qoo10Client("api", "cert", session=s)
    assert c.orders("2", "20261201", "20261215")[0]["OrderNo"] == 111
    c.set_sending_info("111", "Qxpress", "QX123")
    method, url, data, headers = s.calls[-1]
    assert data["TrackingNo"] == "QX123" and headers["GiosisCertificationKey"] == "cert"


def test_shopee_order_paging_and_shop_signature():
    s = FakeSession({"get_order_list": [
        Resp({"response": {"order_list": [{"order_sn": "A"}], "more": True, "next_cursor": "c"}}),
        Resp({"response": {"order_list": [{"order_sn": "B"}], "more": False}}),
    ]})
    c = ShopeeClient(1, "key", 9, "tok", "ref", session=s, clock=lambda: 1000)
    assert c.order_list(77, 0, 10) == ["A", "B"]
    q = s.calls[0][2]
    base = "1/api/v2/order/get_order_list1000tok77"
    assert q["shop_id"] == 77 and q["sign"] == hmac.new(b"key", base.encode(), hashlib.sha256).hexdigest()
    assert s.calls[1][2]["cursor"] == "c"


def test_shopee_ship_dropoff_and_label():
    s = FakeSession({
        "get_shipping_parameter": Resp({"response": {"info_needed": {"dropoff": []}}}),
        "ship_order": Resp({"response": {}}),
        "create_shipping_document": Resp({"response": {}}),
        "get_shipping_document_result": [Resp({"response": {"result_list": [{"status": "PROCESSING"}]}}),
                                         Resp({"response": {"result_list": [{"status": "READY"}]}})],
        "download_shipping_document": Resp(content=b"%PDF", ctype="application/pdf"),
    })
    c = ShopeeClient(1, "key", 9, "tok", "ref", session=s, clock=lambda: 1000)
    c.ship_order(77, "A")
    assert '"dropoff": {}' in s.calls[1][2]
    assert c.shipping_label(77, "A", "TN1", wait=lambda s: None) == b"%PDF"
