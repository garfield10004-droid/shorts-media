"""상품 목록을 마켓에 올린다. 기본은 시험(드라이런): 실제 마켓에 아무것도 보내지 않고
보낼 내용을 out/ 폴더에 JSON 으로 남긴다. `--live` 일 때만 실제로 등록한다."""
from __future__ import annotations

import json
import time
from datetime import datetime
from decimal import Decimal, ROUND_CEILING
from pathlib import Path

from . import amazon as az
from . import qoo10 as q
from . import shopee as sp
from .pricing import PricingConfig, compute

HERE = Path(__file__).resolve().parent.parent
STATE = HERE / "state" / "registered.json"
OUT = HERE / "out"


def load_state(path: Path = STATE) -> dict:
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def save_state(state: dict, path: Path = STATE) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")


def check_qoo10(p, cfg: dict) -> list[str]:
    probs = []
    if not (p.title_ja or p.name_ko):
        probs.append("제목 없음")
    elif not p.title_ja:
        probs.append("일본어 제목 없음")
    if not p.price_krw:
        probs.append("국내가 없음")
    if not p.main_image:
        probs.append("대표 사진 링크 없음")
    if not cfg["categories"].get(p.category, {}).get("qoo10_category"):
        probs.append(f"큐텐 카테고리 번호 없음({p.category or '분류 비어 있음'})")
    if cfg["qoo10"].get("shipping_no") in ("", None):
        probs.append("큐텐 배송 설정 번호 없음")
    return probs


def check_shopee(p, cfg: dict) -> list[str]:
    probs = []
    if not (p.title_en or p.name_ko):
        probs.append("제목 없음")
    elif not p.title_en:
        probs.append("영어 제목 없음")
    if not p.price_krw:
        probs.append("국내가 없음")
    if not p.images:
        probs.append("사진 링크 없음")
    if not cfg["categories"].get(p.category, {}).get("shopee_category_id"):
        probs.append(f"쇼피 카테고리 번호 없음({p.category or '분류 비어 있음'})")
    regions = {r: v for r, v in cfg["shopee"]["regions"].items() if v.get("shop_id")}
    if not regions:
        probs.append("쇼피 게시할 상점(shop_id) 없음")
    return probs


def check_amazon(p, cfg: dict) -> list[str]:
    probs = []
    if not p.asin:
        probs.append("아마존 ASIN 없음(amazon-find 로 찾기)")
    if not p.price_krw:
        probs.append("국내가 없음")
    if not cfg["amazon"].get("seller_id"):
        probs.append("아마존 셀러 ID 없음")
    return probs


def amazon_from_cfg(cfg: dict):
    a = cfg["amazon"]
    return az.AmazonClient(a["client_id"], a["client_secret"], a["refresh_token"], a["seller_id"],
                           a.get("marketplace_id", az.US), host=a.get("host", az.HOST_NA))


def global_price(p, pricing: PricingConfig, cfg: dict) -> float:
    """한국 셀러 글로벌 상품 가격. 기본은 원화(KRW)로 쇼피 등록가와 같은 금액, 100원 올림."""
    r = compute("shopee", p.price_krw, p.weight_g or 0, pricing, p.margin, p.domestic_ship)
    cur = cfg["shopee"].get("global_currency", "KRW").upper()
    if cur == r.currency:
        return r.price
    krw = Decimal(str(r.price)) * Decimal(str(pricing.markets["shopee"].rate))
    return float((krw / 100).to_integral_value(rounding=ROUND_CEILING) * 100)


def _download(url: str) -> bytes:
    import requests
    r = requests.get(url, timeout=30, headers={"User-Agent": "Mozilla/5.0"})
    r.raise_for_status()
    return r.content


def run(products, pricing: PricingConfig, cfg: dict, markets=("qoo10", "shopee", "amazon"), live: bool = False,
        only: set | None = None, limit: int | None = None, qoo10_client=None, shopee_client=None, amazon_client=None,
        downloader=_download, state_path: Path = STATE, out_dir: Path = OUT, sleep=time.sleep) -> dict:
    """반환: {sku: 결과 문자열}. live=False 면 아무것도 보내지 않는다."""
    state = load_state(state_path)
    results, done = {}, 0
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    dry_dir = out_dir / f"dryrun_{stamp}"
    if not live:
        dry_dir.mkdir(parents=True, exist_ok=True)
    if live and "qoo10" in markets and qoo10_client is None:
        qc = cfg["qoo10"]
        qoo10_client = q.Qoo10Client(qc["api_key"], qc["cert_key"])
    if live and "shopee" in markets and shopee_client is None:
        sc = cfg["shopee"]
        shopee_client = sp.ShopeeClient(sc["partner_id"], sc["partner_key"], sc["merchant_id"],
                                        sc["access_token"], sc["refresh_token"], host=sc["host"])
    if live and "amazon" in markets and amazon_client is None:
        amazon_client = amazon_from_cfg(cfg)

    for p in products:
        if only and p.sku not in only:
            continue
        if limit is not None and done >= limit:
            break
        notes = []
        st = state.setdefault(p.sku, {})

        # ---------------- 큐텐
        if "qoo10" in markets and p.upload.get("qoo10"):
            if st.get("qoo10"):
                notes.append(f"큐텐 이미 등록 {st['qoo10']}")
            else:
                probs = check_qoo10(p, cfg)
                price = compute("qoo10", p.price_krw or 0, p.weight_g or 0, pricing, p.margin, p.domestic_ship)
                cat = cfg["categories"].get(p.category, {}).get("qoo10_category", "")
                params = q.build_goods_params(p, price.price, cfg["qoo10"], cat)
                if not live:
                    (dry_dir / f"qoo10_{p.sku}.json").write_text(
                        json.dumps({"problems": probs, "price_jpy": price.price, "profit_krw": round(price.profit_krw),
                                    "params": params}, ensure_ascii=False, indent=2), encoding="utf-8")
                    notes.append(f"큐텐 시험 {price.price:,.0f}엔" + (f" (필요: {', '.join(probs)})" if probs else " 준비됨"))
                elif probs:
                    notes.append(f"큐텐 건너뜀: {', '.join(probs)}")
                else:
                    try:
                        res = qoo10_client.set_new_goods(params)
                        obj = res.get("ResultObject")
                        item_no = (obj.get("GdNo") or obj.get("ItemCode") or obj) if isinstance(obj, dict) else obj
                        st["qoo10"] = str(item_no)
                        notes.append(f"큐텐 등록 {item_no} ({price.price:,.0f}엔)")
                        save_state(state, state_path)
                    except Exception as e:  # 한 상품이 실패해도 다음 상품은 계속
                        notes.append(f"큐텐 오류: {e}")
                    sleep(cfg.get("delay_seconds", 1.5))

        # ---------------- 쇼피
        if "shopee" in markets and p.upload.get("shopee"):
            regions = {r: v for r, v in cfg["shopee"]["regions"].items() if v.get("shop_id")}
            sst = st.setdefault("shopee", {})
            todo = [r for r in (regions or {"SG": {}}) if not sst.get(r)]
            if not todo and sst:
                notes.append("쇼피 이미 등록 " + ",".join(f"{k}:{v}" for k, v in sst.items() if k != "global_item_id"))
            else:
                probs = check_shopee(p, cfg)
                catc = cfg["categories"].get(p.category, {})
                gprice = global_price(p, pricing, cfg) if p.price_krw else 0
                pub = {}
                for r in todo:
                    mk = (regions.get(r) or {}).get("market", "shopee")
                    pr = compute(mk, p.price_krw or 0, p.weight_g or 0, pricing, p.margin, p.domestic_ship)
                    pub[r] = (pr, sp.build_publish_item(p, pr.price, regions.get(r) or {}))
                if not live:
                    body = sp.build_global_item(p, cfg["shopee"], catc, gprice, ["<사진 올린 뒤 받는 번호>"])
                    (dry_dir / f"shopee_{p.sku}.json").write_text(json.dumps({
                        "problems": probs, "images_to_upload": p.images[:9], "global_item": body,
                        "publish": {r: {"profit_krw": round(v[0].profit_krw), "item": v[1]} for r, v in pub.items()},
                    }, ensure_ascii=False, indent=2), encoding="utf-8")
                    pr_txt = ", ".join(f"{r} {v[0].price:g}{v[0].currency}" for r, v in pub.items())
                    notes.append(f"쇼피 시험 {pr_txt}" + (f" (필요: {', '.join(probs)})" if probs else " 준비됨"))
                elif probs:
                    notes.append(f"쇼피 건너뜀: {', '.join(probs)}")
                else:
                    try:
                        gid = sst.get("global_item_id")
                        if not gid:
                            ids = [shopee_client.upload_image(downloader(u), f"{p.sku}_{i}.jpg")
                                   for i, u in enumerate(p.images[:9])]
                            body = sp.build_global_item(p, cfg["shopee"], catc, gprice, ids)
                            gid = shopee_client.add_global_item(body)
                            sst["global_item_id"] = gid
                            save_state(state, state_path)
                        for r in todo:
                            task = shopee_client.create_publish_task(gid, regions[r]["shop_id"], r, pub[r][1])
                            res = {}
                            for _ in range(10):
                                sleep(3)
                                res = shopee_client.publish_result(task)
                                if res.get("publish_status") in ("success", "failed"):
                                    break
                            if res.get("publish_status") == "success":
                                sst[r] = (res.get("success") or {}).get("item_id", f"task{task}")
                                notes.append(f"쇼피 {r} 등록 {sst[r]} ({pub[r][0].price:g}{pub[r][0].currency})")
                            else:
                                if res.get("publish_status") != "failed":   # 아직 처리 중: 다시 게시하지 않게 표시
                                    sst[r] = f"처리중 task{task}"
                                notes.append(f"쇼피 {r} 게시 {res.get('publish_status', '확인 중')}: "
                                             f"{(res.get('failed') or {}).get('failed_reason', '')} (작업 {task})")
                            save_state(state, state_path)
                    except Exception as e:
                        notes.append(f"쇼피 오류: {e}")
                    sleep(cfg.get("delay_seconds", 1.5))

        # ---------------- 아마존 (기존 ASIN 에 판매 조건 붙이기)
        if "amazon" in markets and p.upload.get("amazon"):
            if st.get("amazon"):
                notes.append(f"아마존 이미 등록 {st['amazon']}")
            else:
                probs = check_amazon(p, cfg)
                price = compute("amazon", p.price_krw or 0, p.weight_g or 0, pricing, p.margin, p.domestic_ship)
                body = az.build_offer(p, price.price, cfg["amazon"], cfg["amazon"].get("marketplace_id", az.US))
                if not live:
                    (dry_dir / f"amazon_{p.sku}.json").write_text(json.dumps(
                        {"problems": probs, "price_usd": price.price, "profit_krw": round(price.profit_krw),
                         "body": body}, ensure_ascii=False, indent=2), encoding="utf-8")
                    notes.append(f"아마존 시험 {price.price:g}USD" + (f" (필요: {', '.join(probs)})" if probs else " 준비됨"))
                elif probs:
                    notes.append(f"아마존 건너뜀: {', '.join(probs)}")
                else:
                    try:
                        res = amazon_client.put_offer(p.sku, body)
                        status = res.get("status", "")
                        issues = [i.get("message", "") for i in res.get("issues", []) if i.get("severity") == "ERROR"]
                        if status == "ACCEPTED" and not issues:
                            st["amazon"] = p.asin
                            notes.append(f"아마존 등록 {p.asin} ({price.price:g}USD)")
                            save_state(state, state_path)
                        else:
                            notes.append(f"아마존 {status or '거절'}: {'; '.join(issues)[:200]}")
                    except Exception as e:
                        notes.append(f"아마존 오류: {e}")
                    sleep(cfg.get("delay_seconds", 1.5))

        if not st.get("shopee"):
            st.pop("shopee", None)
        if not st:
            state.pop(p.sku, None)
        if notes:
            results[p.sku] = " / ".join(notes)
            done += 1
    if live:
        save_state(state, state_path)
    return results
