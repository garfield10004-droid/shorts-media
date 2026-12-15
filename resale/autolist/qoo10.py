"""큐텐 재팬 QSM API.

확인한 내용(공개 자료 기준, 셀러 가입 후 QSM의 API 안내서로 다시 확인할 것):
- 주소: https://api.qoo10.jp/GMKT.INC.Front.QAPIService/ebayjapan.qapi/<메서드>
- 머리글: GiosisCertificationKey(첫 호출은 API 키, 이후엔 발급받은 판매 인증키), QAPIVersion
- 인증키: CertificationAPI.CreateCertificationKey (user_id, pwd) → ResultObject 에 판매 인증키(최대 1년)
- 상품 등록: ItemsBasic.SetNewGoods (QAPIVersion 1.1). 사진은 URL로 넘김(StandardImage)
- 카테고리: CommonInfoLookup.GetCatagoryListAll, 배송 설정 번호: ItemsLookup.GetSellerDeliveryGroupInfo
API 키는 QSM 안의 문의(채팅)로 신청해서 받는다.
"""
from __future__ import annotations

import html as htmllib
from datetime import date, timedelta

BASE = "https://api.qoo10.jp/GMKT.INC.Front.QAPIService/ebayjapan.qapi"


class Qoo10Error(RuntimeError):
    pass


class Qoo10Client:
    def __init__(self, api_key: str = "", cert_key: str = "", base: str = BASE, session=None, timeout: int = 30):
        self.api_key = api_key
        self.cert_key = cert_key
        self.base = base.rstrip("/")
        self.timeout = timeout
        if session is None:
            import requests
            session = requests.Session()
        self.session = session

    def call(self, method: str, params: dict, version: str = "1.0", use_api_key: bool = False) -> dict:
        key = self.api_key if use_api_key else self.cert_key
        if not key:
            raise Qoo10Error("큐텐 키가 없어요 (settings.json 의 qoo10.api_key / cert_key)")
        data = {"returnType": "application/json", **{k: v for k, v in params.items() if v is not None}}
        r = self.session.post(f"{self.base}/{method}", data=data, timeout=self.timeout, headers={
            "GiosisCertificationKey": key, "QAPIVersion": version,
            "Content-Type": "application/x-www-form-urlencoded",
        })
        r.raise_for_status()
        try:
            res = r.json()
        except ValueError:
            raise Qoo10Error(f"{method}: JSON 아님: {r.text[:200]}")
        code = res.get("ResultCode", res.get("resultCode"))
        if str(code) not in ("0", "None") and code is not None:
            raise Qoo10Error(f"{method} 실패 ({code}): {res.get('ResultMsg') or res.get('resultMsg')}")
        return res

    def create_cert_key(self, user_id: str, password: str) -> str:
        res = self.call("CertificationAPI.CreateCertificationKey", {"user_id": user_id, "pwd": password},
                        use_api_key=True)
        key = res.get("ResultObject")
        if not key:
            raise Qoo10Error(f"인증키가 비어 있어요: {res}")
        self.cert_key = key
        return key

    def categories(self) -> dict:
        return self.call("CommonInfoLookup.GetCatagoryListAll", {"lang_cd": "JP"})

    def delivery_groups(self) -> dict:
        return self.call("ItemsLookup.GetSellerDeliveryGroupInfo", {})

    def set_new_goods(self, params: dict) -> dict:
        return self.call("ItemsBasic.SetNewGoods", params, version="1.1")

    # ---------------------------------------------------------- 주문·발송
    # ShippingBasic.GetShippingInfo_v3: ShippingStat(1 배송대기, 2 배송요청, 3 주문확인), search_Sdate/Edate(yyyyMMdd)
    # ShippingBasic.SetSendingInfo: OrderNo, ShippingCorp(택배사), TrackingNo(송장번호) → '발송 완료'
    def orders(self, stat: str = "2", sdate: str = "", edate: str = "", condition: str = "1") -> list[dict]:
        res = self.call("ShippingBasic.GetShippingInfo_v3", {"ShippingStat": stat, "search_Sdate": sdate,
                                                             "search_Edate": edate, "search_condition": condition})
        rows = res.get("ResultObject") or []
        return rows if isinstance(rows, list) else [rows]

    def set_sending_info(self, order_no: str, corp: str, tracking_no: str) -> dict:
        return self.call("ShippingBasic.SetSendingInfo", {"OrderNo": order_no, "ShippingCorp": corp,
                                                          "TrackingNo": tracking_no})


def description_html(product, title: str) -> str:
    imgs = "".join(f'<p><img src="{htmllib.escape(u)}" style="max-width:100%"></p>' for u in product.images)
    spec = f"<p>{htmllib.escape(product.spec)}</p>" if product.spec else ""
    return (f"<h3>{htmllib.escape(title)}</h3>{spec}"
            "<p>韓国から直送いたします。ご注文確認後、韓国で正規品を購入し発送します（通常7〜14日でお届け）。</p>"
            f"{imgs}")


def build_goods_params(product, price_jpy: float, qcfg: dict, category_code: str) -> dict:
    """ItemsBasic.SetNewGoods 파라미터."""
    title = (product.title_ja or product.name_ko)[:100]
    weight_kg = round((product.weight_g or 500) / 1000, 2)
    return {
        "SecondSubCat": category_code,
        "ItemTitle": title,
        "SellerCode": product.sku,
        "IndustrialCodeType": "",
        "IndustrialCode": "",
        "BrandNo": qcfg.get("brand_no", ""),
        "ModelNM": "",
        "ProductionPlaceType": "2",            # 2 = 해외
        "ProductionPlace": "韓国",
        "Weight": str(weight_kg),
        "AdultYN": "N",
        "ContactInfo": qcfg.get("contact_info", ""),
        "StandardImage": product.main_image,
        "ItemDescription": description_html(product, title),
        "RetailPrice": "0",
        "ItemPrice": str(int(price_jpy)),
        "TaxRate": "S",
        "ItemQty": str(product.stock or 10),
        "ExpireDate": (date.today() + timedelta(days=int(qcfg.get("expire_days", 365)))).isoformat(),
        "ShippingNo": str(qcfg.get("shipping_no", "")),
        "AvailableDateType": str(qcfg.get("available_date_type", "0")),
        "AvailableDateValue": str(qcfg.get("available_date_value", "3")),
        "Keyword": qcfg.get("keyword", "韓国直送,韓国"),
    }

