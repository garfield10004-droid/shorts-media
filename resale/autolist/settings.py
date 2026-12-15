"""키·카테고리·배송 설정 (resale/settings.json, 저장소에 올리지 않음).

환경변수로도 넣을 수 있다: QOO10_API_KEY, QOO10_USER_ID, QOO10_PASSWORD, QOO10_CERT_KEY,
SHOPEE_PARTNER_ID, SHOPEE_PARTNER_KEY, SHOPEE_MERCHANT_ID, SHOPEE_ACCESS_TOKEN, SHOPEE_REFRESH_TOKEN
"""
from __future__ import annotations

import copy
import json
import os
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
DEFAULT_PATH = HERE / "settings.json"

DEFAULTS = {
    "qoo10": {
        "api_key": "", "user_id": "", "password": "", "cert_key": "",
        "shipping_no": "",               # QSM 배송 설정 번호 (qoo10-lookup 으로 확인)
        "available_date_type": "0", "available_date_value": "3",
        "expire_days": 365, "contact_info": "", "brand_no": "",
        "keyword": "韓国直送,韓国",
        "shipping_corp": "Qxpress",      # 발송 처리 때 넣는 택배사 이름
    },
    "shopee": {
        "host": "https://partner.shopeemobile.com",
        "partner_id": "", "partner_key": "", "main_account_id": "", "merchant_id": "",
        "access_token": "", "refresh_token": "", "redirect_url": "https://garfield10004-droid.github.io/shorts-media/",
        "global_currency": "KRW",        # 글로벌 상품 가격 통화(한국 셀러) — 가입 후 확인
        "days_to_ship": 3,
        "dimension": {"package_length": 20, "package_width": 15, "package_height": 10},
        "regions": {                       # 게시할 나라: shop_id 는 shopee-shops 로 확인
            "SG": {"shop_id": "", "market": "shopee", "logistic_ids": [], "use_english_title": True},
        },
    },
    "amazon": {
        "client_id": "", "client_secret": "", "refresh_token": "",   # SP-API 앱(LWA) 값
        "seller_id": "", "marketplace_id": "ATVPDKIKX0DER",           # 미국
        "host": "https://sellingpartnerapi-na.amazon.com",
        "handling_days": 5,                # 주문 후 발송까지 걸리는 날
        "shipping_template": "",           # 셀러센트럴 배송 템플릿 이름(비우면 기본)
        "carrier_code": "Other", "carrier_name": "Korea Post", "shipping_method": "K-Packet",
    },
    # 분류(엑셀 '분류' 칸) → 마켓 카테고리 번호
    "categories": {
        "화장품": {"qoo10_category": "", "shopee_category_id": "", "brand_id": 0, "brand_name": "NoBrand",
                 "attribute_list": []},
        "식품": {"qoo10_category": "", "shopee_category_id": "", "brand_id": 0, "brand_name": "NoBrand",
               "attribute_list": []},
    },
    # 수집할 때 무게를 모르면 쓰는 기본값(g)
    "default_weight_g": {"화장품": 300, "식품": 500},
    "upload_flags": {"qoo10": True, "shopee": True, "amazon": True},
    "delay_seconds": 1.5,
    # 기본 파일(resale/ 폴더 기준). 명령에서 다른 파일을 줄 수도 있다.
    "files": {"products": "상품목록.xlsx", "orders": "주문관리.xlsx"},
    "chrome_profile": "state/chrome-profile",
    "order_days": 7,                     # 주문 수집할 기간(일)
    "source_rates": {},                  # 원화가 아닌 소싱처 환율, 예 {"CNY": 190}
}

ENV = {
    ("qoo10", "api_key"): "QOO10_API_KEY", ("qoo10", "user_id"): "QOO10_USER_ID",
    ("qoo10", "password"): "QOO10_PASSWORD", ("qoo10", "cert_key"): "QOO10_CERT_KEY",
    ("shopee", "partner_id"): "SHOPEE_PARTNER_ID", ("shopee", "partner_key"): "SHOPEE_PARTNER_KEY",
    ("shopee", "merchant_id"): "SHOPEE_MERCHANT_ID", ("shopee", "access_token"): "SHOPEE_ACCESS_TOKEN",
    ("shopee", "refresh_token"): "SHOPEE_REFRESH_TOKEN",
    ("amazon", "client_id"): "AMAZON_CLIENT_ID", ("amazon", "client_secret"): "AMAZON_CLIENT_SECRET",
    ("amazon", "refresh_token"): "AMAZON_REFRESH_TOKEN", ("amazon", "seller_id"): "AMAZON_SELLER_ID", ("shopee", "main_account_id"): "SHOPEE_MAIN_ACCOUNT_ID",
}


def _merge(base: dict, over: dict) -> dict:
    out = copy.deepcopy(base)
    for k, v in (over or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _merge(out[k], v)
        else:
            out[k] = v
    return out


def load(path: str | Path | None = None) -> dict:
    path = Path(path) if path else DEFAULT_PATH
    data = {}
    if path.exists():
        data = json.loads(path.read_text(encoding="utf-8"))
    cfg = _merge(DEFAULTS, data)
    for (sec, key), env in ENV.items():
        if os.environ.get(env):
            cfg[sec][key] = os.environ[env]
    cfg["_path"] = str(path)
    return cfg


def save_keys(cfg: dict, section: str, values: dict) -> None:
    """발급받은 인증키·토큰을 settings.json 에 저장(다른 값은 그대로)."""
    path = Path(cfg.get("_path") or DEFAULT_PATH)
    data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    data.setdefault(section, {}).update(values)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    cfg[section].update(values)
