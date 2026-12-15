"""아마존 미국 판매 (Selling Partner API).

한국 화장품·식품은 대부분 아마존에 이미 상품 페이지(ASIN)가 있어서, 새 상품 페이지를 만들지 않고
그 ASIN 에 판매 조건(가격·수량)만 붙인다(LISTING_OFFER_ONLY). ASIN 은 `amazon-find` 로 찾아
상품목록의 '아마존 ASIN' 칸에 적는다.

인증: LWA(Login with Amazon) refresh token → access token, 요청 헤더 x-amz-access-token.
주문: Orders API v0 (Unshipped), 발송: confirmShipment (송장번호 입력).
"""
from __future__ import annotations

import json
import time
from datetime import datetime, timezone
from urllib.parse import quote

LWA_URL = "https://api.amazon.com/auth/o2/token"
HOST_NA = "https://sellingpartnerapi-na.amazon.com"
US = "ATVPDKIKX0DER"


class AmazonError(RuntimeError):
    pass


class AmazonClient:
    def __init__(self, client_id="", client_secret="", refresh_token="", seller_id="", marketplace_id=US,
                 host=HOST_NA, session=None, timeout=30, clock=time.time):
        self.client_id, self.client_secret, self.refresh_token = client_id, client_secret, refresh_token
        self.seller_id, self.marketplace_id = seller_id, marketplace_id
        self.host = host.rstrip("/")
        self.timeout, self.clock = timeout, clock
        self._token, self._exp = "", 0
        if session is None:
            import requests
            session = requests.Session()
        self.session = session

    # ------------------------------------------------------------ 인증·호출
    def token(self) -> str:
        if self._token and self.clock() < self._exp - 60:
            return self._token
        if not (self.client_id and self.client_secret and self.refresh_token):
            raise AmazonError("아마존 키가 없어요 (settings.json 의 amazon.client_id / client_secret / refresh_token)")
        r = self.session.post(LWA_URL, data={"grant_type": "refresh_token", "refresh_token": self.refresh_token,
                                             "client_id": self.client_id, "client_secret": self.client_secret},
                              timeout=self.timeout)
        res = self._json(r, "token")
        self._token = res["access_token"]
        self._exp = self.clock() + int(res.get("expires_in", 3600))
        return self._token

    def _json(self, r, what):
        try:
            res = r.json()
        except ValueError:
            raise AmazonError(f"{what}: JSON 아님 ({r.status_code}) {r.text[:200]}")
        if r.status_code >= 400 or res.get("errors"):
            errs = res.get("errors") or [res]
            raise AmazonError(f"{what} 실패 ({r.status_code}): " +
                              "; ".join(str(e.get("message") or e.get("error_description") or e) for e in errs))
        return res

    def _req(self, method, path, params=None, body=None):
        h = {"x-amz-access-token": self.token(), "Content-Type": "application/json"}
        url = self.host + path
        if method == "GET":
            r = self.session.get(url, params=params, headers=h, timeout=self.timeout)
        else:
            r = self.session.request(method, url, params=params, data=json.dumps(body or {}), headers=h,
                                     timeout=self.timeout)
        return self._json(r, path)

    # ------------------------------------------------------------ 상품
    def find_asin(self, keywords: str, limit: int = 5) -> list[dict]:
        res = self._req("GET", "/catalog/2022-04-01/items",
                        {"keywords": keywords, "marketplaceIds": self.marketplace_id, "includedData": "summaries",
                         "pageSize": limit})
        out = []
        for it in res.get("items", []):
            s = next((x for x in it.get("summaries", []) if x.get("marketplaceId") == self.marketplace_id),
                     (it.get("summaries") or [{}])[0])
            out.append({"asin": it.get("asin"), "title": s.get("itemName", ""), "brand": s.get("brand", "")})
        return out

    def put_offer(self, sku: str, body: dict) -> dict:
        path = f"/listings/2021-08-01/items/{quote(self.seller_id)}/{quote(sku)}"
        return self._req("PUT", path, {"marketplaceIds": self.marketplace_id}, body)

    # ------------------------------------------------------------ 주문·발송
    def orders(self, created_after: str, statuses=("Unshipped", "PartiallyShipped")) -> list[dict]:
        out, token = [], ""
        while True:
            q = {"NextToken": token, "MarketplaceIds": self.marketplace_id} if token else {
                "MarketplaceIds": self.marketplace_id, "CreatedAfter": created_after,
                "OrderStatuses": ",".join(statuses)}
            p = self._req("GET", "/orders/v0/orders", q).get("payload", {})
            out += p.get("Orders", [])
            token = p.get("NextToken") or ""
            if not token:
                return out

    def order_items(self, order_id: str) -> list[dict]:
        out, token = [], ""
        while True:
            p = self._req("GET", f"/orders/v0/orders/{order_id}/orderItems",
                          {"NextToken": token} if token else None).get("payload", {})
            out += p.get("OrderItems", [])
            token = p.get("NextToken") or ""
            if not token:
                return out

    def confirm_shipment(self, order_id: str, items: list[dict], carrier_code: str, carrier_name: str,
                         tracking_no: str, shipping_method: str = "Standard", ship_date: str | None = None) -> None:
        """items: [{"orderItemId": ..., "quantity": n}]"""
        body = {"marketplaceId": self.marketplace_id, "packageDetail": {
            "packageReferenceId": "1", "carrierCode": carrier_code, "carrierName": carrier_name,
            "shippingMethod": shipping_method, "trackingNumber": tracking_no,
            "shipDate": ship_date or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "orderItems": items}}
        path = f"/orders/v0/orders/{order_id}/shipmentConfirmation"
        h = {"x-amz-access-token": self.token(), "Content-Type": "application/json"}
        r = self.session.request("POST", self.host + path, data=json.dumps(body), headers=h, timeout=self.timeout)
        if r.status_code >= 400:   # 성공하면 본문이 비어 있음(204)
            self._json(r, path)


def build_offer(p, price_usd: float, cfg: dict, marketplace_id: str = US) -> dict:
    """기존 ASIN 에 판매 조건만 붙이는 요청 본문."""
    mk = {"marketplace_id": marketplace_id}
    attrs = {
        "condition_type": [{"value": "new_new", **mk}],
        "merchant_suggested_asin": [{"value": p.asin, **mk}],
        "fulfillment_availability": [{"fulfillment_channel_code": "DEFAULT", "quantity": int(p.stock or 0),
                                      "lead_time_to_ship_max_days": int(cfg.get("handling_days", 5))}],
        "purchasable_offer": [{"currency": "USD", "audience": "ALL", **mk,
                               "our_price": [{"schedule": [{"value_with_tax": float(price_usd)}]}]}],
    }
    if cfg.get("shipping_template"):
        attrs["merchant_shipping_group"] = [{"value": cfg["shipping_template"], **mk}]
    return {"productType": "PRODUCT", "requirements": "LISTING_OFFER_ONLY", "attributes": attrs}
