"""쇼피 오픈 플랫폼 API v2 — 한국 셀러(쇼피코리아, KRSC)용 글로벌 상품 방식.

한국 셀러는 '글로벌 상품'을 먼저 만들고, 나라별 상점(SG, MY …)에 '게시 작업'으로 올린다.
- 호스트: https://partner.shopeemobile.com (시험 서버는 설정의 shopee.host 로 바꿈)
- 서명: HMAC-SHA256(partner_key, partner_id + 경로 + timestamp [+ access_token + merchant_id])
- 권한 받기: /api/v2/shop/auth_partner → 메인 계정으로 로그인·승인 → code
- 토큰: /api/v2/auth/token/get (code, main_account_id), 갱신 /api/v2/auth/access_token/get (4시간마다)
- 사진: /api/v2/media_space/upload_image → image_id
- 등록: /api/v2/global_product/add_global_item → global_item_id
- 게시: /api/v2/global_product/create_publish_task (global_item_id, shop_id, shop_region, item)
        → /api/v2/global_product/get_publish_task_result
- 상점 목록: /api/v2/merchant/get_shop_list_by_merchant
가입 후 쇼피 개발자 센터 문서로 필드를 한 번 더 확인할 것(특히 카테고리 필수 속성·배송 채널 번호).
"""
from __future__ import annotations

import hashlib
import hmac
import json
import time
from urllib.parse import urlencode

HOST = "https://partner.shopeemobile.com"


class ShopeeError(RuntimeError):
    pass


def sign(partner_key: str, base: str) -> str:
    return hmac.new(partner_key.encode(), base.encode(), hashlib.sha256).hexdigest()


class ShopeeClient:
    def __init__(self, partner_id: int | str = 0, partner_key: str = "", merchant_id: int | str = 0,
                 access_token: str = "", refresh_token: str = "", host: str = HOST, session=None, timeout: int = 30,
                 clock=time.time):
        self.partner_id = int(partner_id or 0)
        self.partner_key = partner_key
        self.merchant_id = int(merchant_id or 0)
        self.access_token = access_token
        self.refresh_token = refresh_token
        self.host = host.rstrip("/")
        self.timeout = timeout
        self.clock = clock
        if session is None:
            import requests
            session = requests.Session()
        self.session = session

    # -------------------------------------------------------- 서명·호출
    def _public_query(self, path: str) -> dict:
        ts = int(self.clock())
        s = sign(self.partner_key, f"{self.partner_id}{path}{ts}")
        return {"partner_id": self.partner_id, "timestamp": ts, "sign": s}

    def _merchant_query(self, path: str) -> dict:
        if not (self.access_token and self.merchant_id):
            raise ShopeeError("쇼피 토큰·merchant_id 가 없어요 (shopee-token 먼저)")
        ts = int(self.clock())
        s = sign(self.partner_key, f"{self.partner_id}{path}{ts}{self.access_token}{self.merchant_id}")
        return {"partner_id": self.partner_id, "timestamp": ts, "access_token": self.access_token,
                "merchant_id": self.merchant_id, "sign": s}

    def _check(self, r, path):
        try:
            res = r.json()
        except ValueError:
            raise ShopeeError(f"{path}: JSON 아님 ({r.status_code}) {r.text[:200]}")
        if res.get("error"):
            raise ShopeeError(f"{path} 실패: {res.get('error')} {res.get('message', '')}")
        return res

    def _shop_query(self, path: str, shop_id) -> dict:
        if not (self.access_token and shop_id):
            raise ShopeeError("쇼피 토큰·shop_id 가 없어요")
        ts = int(self.clock())
        s = sign(self.partner_key, f"{self.partner_id}{path}{ts}{self.access_token}{int(shop_id)}")
        return {"partner_id": self.partner_id, "timestamp": ts, "access_token": self.access_token,
                "shop_id": int(shop_id), "sign": s}

    def get(self, path: str, params: dict | None = None, shop_id=None) -> dict:
        base = self._shop_query(path, shop_id) if shop_id else self._merchant_query(path)
        q = {**base, **(params or {})}
        r = self.session.get(self.host + path, params=q, timeout=self.timeout)
        return self._check(r, path)

    def post(self, path: str, body: dict, public: bool = False, shop_id=None, raw: bool = False):
        if public:
            q = self._public_query(path)
        else:
            q = self._shop_query(path, shop_id) if shop_id else self._merchant_query(path)
        r = self.session.post(f"{self.host}{path}?{urlencode(q)}", data=json.dumps(body),
                              headers={"Content-Type": "application/json"}, timeout=self.timeout)
        if raw:  # 송장 PDF 처럼 파일로 돌아오는 응답
            if "json" in (r.headers.get("Content-Type") or ""):
                self._check(r, path)
            return r.content
        return self._check(r, path)

    # -------------------------------------------------------- 권한
    def auth_url(self, redirect: str) -> str:
        path = "/api/v2/shop/auth_partner"
        return f"{self.host}{path}?{urlencode({**self._public_query(path), 'redirect': redirect})}"

    def get_token(self, code: str, main_account_id: int | str) -> dict:
        res = self.post("/api/v2/auth/token/get",
                        {"code": code, "partner_id": self.partner_id, "main_account_id": int(main_account_id)},
                        public=True)
        self.access_token = res.get("access_token", "")
        self.refresh_token = res.get("refresh_token", "")
        ids = res.get("merchant_id_list") or []
        if ids and not self.merchant_id:
            self.merchant_id = int(ids[0])
        return res

    def refresh(self) -> dict:
        res = self.post("/api/v2/auth/access_token/get",
                        {"refresh_token": self.refresh_token, "partner_id": self.partner_id,
                         "merchant_id": self.merchant_id}, public=True)
        self.access_token = res.get("access_token", self.access_token)
        self.refresh_token = res.get("refresh_token", self.refresh_token)
        return res

    # -------------------------------------------------------- 조회
    def shops(self) -> dict:
        return self.get("/api/v2/merchant/get_shop_list_by_merchant", {"page_no": 1, "page_size": 100})

    def categories(self, language: str = "en") -> dict:
        return self.get("/api/v2/global_product/get_category", {"language": language})

    def attribute_tree(self, category_id: int, language: str = "en") -> dict:
        return self.get("/api/v2/global_product/get_attribute_tree",
                        {"category_id_list": category_id, "language": language})

    # -------------------------------------------------------- 등록
    def upload_image(self, data: bytes, filename: str = "image.jpg") -> str:
        path = "/api/v2/media_space/upload_image"
        q = self._merchant_query(path)
        r = self.session.post(f"{self.host}{path}?{urlencode(q)}", files={"image": (filename, data)},
                              timeout=self.timeout)
        res = self._check(r, path).get("response", {})
        info = res.get("image_info") or (res.get("image_info_list") or [{}])[0].get("image_info", {})
        image_id = info.get("image_id")
        if not image_id:
            raise ShopeeError(f"사진 번호가 없어요: {res}")
        return image_id

    def add_global_item(self, body: dict) -> int:
        res = self.post("/api/v2/global_product/add_global_item", body)
        return int(res["response"]["global_item_id"])

    def create_publish_task(self, global_item_id: int, shop_id: int, region: str, item: dict) -> int:
        res = self.post("/api/v2/global_product/create_publish_task",
                        {"global_item_id": global_item_id, "shop_id": int(shop_id), "shop_region": region,
                         "item": item})
        return int(res["response"]["publish_task_id"])

    def publish_result(self, task_id: int) -> dict:
        return self.get("/api/v2/global_product/get_publish_task_result", {"publish_task_id": task_id})["response"]


    # -------------------------------------------------------- 주문·발송 (상점 단위)
    def order_list(self, shop_id, time_from: int, time_to: int, status: str = "READY_TO_SHIP") -> list[str]:
        """기간(최대 15일) 안의 주문번호 목록."""
        sns, cursor = [], ""
        while True:
            q = {"time_range_field": "create_time", "time_from": time_from, "time_to": time_to,
                 "page_size": 100, "order_status": status}
            if cursor:
                q["cursor"] = cursor
            res = self.get("/api/v2/order/get_order_list", q, shop_id=shop_id).get("response", {})
            sns += [o["order_sn"] for o in res.get("order_list", [])]
            cursor = res.get("next_cursor") or ""
            if not res.get("more") or not cursor:
                return sns

    def order_detail(self, shop_id, order_sns: list[str]) -> list[dict]:
        out = []
        for i in range(0, len(order_sns), 50):
            res = self.get("/api/v2/order/get_order_detail",
                           {"order_sn_list": ",".join(order_sns[i:i + 50]),
                            "response_optional_fields": "item_list,total_amount,pay_time,buyer_username,package_list"},
                           shop_id=shop_id)
            out += res.get("response", {}).get("order_list", [])
        return out

    def shipping_parameter(self, shop_id, order_sn: str) -> dict:
        return self.get("/api/v2/logistics/get_shipping_parameter", {"order_sn": order_sn},
                        shop_id=shop_id).get("response", {})

    def ship_order(self, shop_id, order_sn: str, param: dict | None = None) -> None:
        """발송 준비(arrange shipment). 한국 셀러는 보통 dropoff(집하지로 보냄)."""
        param = param if param is not None else self.shipping_parameter(shop_id, order_sn)
        need = param.get("info_needed") or {}
        body = {"order_sn": order_sn}
        if "pickup" in need:
            addr = next((a for a in (param.get("pickup") or {}).get("address_list", [])
                         if "pickup_address" in (a.get("address_flag") or [])),
                        ((param.get("pickup") or {}).get("address_list") or [{}])[0])
            slot = (addr.get("time_slot_list") or [{}])[0]
            body["pickup"] = {k: v for k, v in {"address_id": addr.get("address_id"),
                                                 "pickup_time_id": slot.get("pickup_time_id")}.items() if v}
        else:
            body["dropoff"] = {}
        self.post("/api/v2/logistics/ship_order", body, shop_id=shop_id)

    def tracking_number(self, shop_id, order_sn: str) -> str:
        res = self.get("/api/v2/logistics/get_tracking_number",
                       {"order_sn": order_sn, "response_optional_fields": "first_mile_tracking_number"},
                       shop_id=shop_id).get("response", {})
        return res.get("tracking_number") or ""

    def shipping_label(self, shop_id, order_sn: str, tracking_no: str, wait=time.sleep, tries: int = 10) -> bytes:
        """송장(라벨) PDF 를 만들어 내려받는다."""
        order = [{"order_sn": order_sn, "tracking_number": tracking_no}]
        self.post("/api/v2/logistics/create_shipping_document", {"order_list": order}, shop_id=shop_id)
        for _ in range(tries):
            res = self.post("/api/v2/logistics/get_shipping_document_result",
                            {"order_list": [{"order_sn": order_sn}]}, shop_id=shop_id)
            st = ((res.get("response") or {}).get("result_list") or [{}])[0].get("status")
            if st == "READY":
                break
            if st == "FAILED":
                raise ShopeeError(f"{order_sn} 송장 만들기 실패")
            wait(3)
        return self.post("/api/v2/logistics/download_shipping_document",
                         {"order_list": [{"order_sn": order_sn}]}, shop_id=shop_id, raw=True)


def description_text(product, title: str) -> str:
    lines = [title]
    if product.spec:
        lines.append(product.spec)
    lines += ["", "Shipped directly from Korea. 100% authentic product purchased in Korea after your order.",
              "Delivery usually takes 7-14 days.", "", f"Product: {product.name_ko}"]
    return "\n".join(lines)


def build_global_item(product, sp_cfg: dict, cat_cfg: dict, global_price: float, image_ids: list) -> dict:
    title = (product.title_en or product.name_ko)[:120]
    body = {
        "category_id": int(cat_cfg.get("shopee_category_id") or 0),
        "global_item_name": title,
        "description": description_text(product, title),
        "global_item_sku": product.sku,
        "original_price": global_price,
        "weight": round((product.weight_g or 500) / 1000, 3),
        "dimension": sp_cfg.get("dimension", {"package_length": 20, "package_width": 15, "package_height": 10}),
        "pre_order": {"days_to_ship": int(sp_cfg.get("days_to_ship", 3))},
        "condition": "NEW",
        "seller_stock": [{"stock": int(product.stock or 10)}],
        "image": {"image_id_list": image_ids},
        "brand": {"brand_id": int(cat_cfg.get("brand_id", 0)),
                  "original_brand_name": cat_cfg.get("brand_name", "NoBrand")},
    }
    if cat_cfg.get("attribute_list"):
        body["attribute_list"] = cat_cfg["attribute_list"]
    return body


def build_publish_item(product, local_price: float, region_cfg: dict) -> dict:
    item = {"original_price": local_price, "item_status": "NORMAL"}
    if region_cfg.get("use_english_title", True) and product.title_en:
        item["item_name"] = product.title_en[:120]
    if region_cfg.get("logistic_ids"):
        item["logistic"] = [{"logistic_id": int(i), "enabled": True} for i in region_cfg["logistic_ids"]]
    return item
