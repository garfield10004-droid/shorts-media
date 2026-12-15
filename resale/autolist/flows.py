"""세 가지 흐름(한 프로그램 안의 메뉴).

1) 상품 등록: 쿠팡·네이버 링크(또는 검색어) → 정보 수집 → 가격 계산 → 큐텐·쇼피 등록
2) 주문 처리: 큐텐·쇼피 새 주문 수집 → 주문관리표에 추가 → 쿠팡·네이버 장바구니에 담기(결제는 지니 님)
3) 발송 처리: 주문관리표에서 '도착'에 O 표시한 주문 → 큐텐·쇼피·아마존 발송 처리(쇼피는 송장 PDF 저장)
              → 산 곳(쿠팡·네이버)에서 구매확정

live=False(기본)면 마켓·쇼핑몰에 아무것도 보내지 않고, 할 일만 보여 준다.
"""
from __future__ import annotations

import json
import time
from datetime import datetime, timedelta
from pathlib import Path

from . import catalog, orders as om, uploader

HERE = Path(__file__).resolve().parent.parent


# ================================================================ 1) 상품 등록
def register(file, links, cfg, *, live=False, fetch=None, parse=None, translate=False, mode="auto",
             profile=None, uploader_kw=None, log=print) -> dict:
    """링크를 수집해 목록에 붙이고, 그 상품들만 바로 등록(또는 시험)한다."""
    from . import collect
    fetch = fetch or (lambda u: collect.fetch(u, mode=mode, profile_dir=profile))
    parse = parse or collect.parse_product
    file = Path(file)
    have = catalog.load_products(file) if file.exists() else []
    known = {p.source_url: p.sku for p in have}
    new, skus = [], []
    for url in links:
        if url in known:
            skus.append(known[url])
            log(f"이미 목록에 있음 → 등록만 확인: {known[url]}")
            continue
        try:
            info = parse(url, fetch(url))
        except Exception as e:
            log(f"못 읽음: {url} ({e})")
            continue
        if not info.get("name"):
            log(f"상품명을 못 찾음(막혔을 수 있음): {url}")
            continue
        sku = catalog.next_sku([p.sku for p in have] + [p.sku for p in new])
        prod = collect.to_product(info, sku, cfg["default_weight_g"], cfg["upload_flags"])
        if translate:
            from .translate import fill_titles
            fill_titles(prod)
        new.append(prod)
        skus.append(sku)
        log(f"수집 {sku} {info.get('price') or '?'}원 사진 {len(info.get('images') or [])}장  {info['name'][:40]}")
    if new:
        catalog.append_products(file, new)
    if not skus:
        return {}
    pricing = catalog.load_pricing(file)
    prods = catalog.load_products(file)
    res = uploader.run(prods, pricing, cfg, live=live, only=set(skus), **(uploader_kw or {}))
    if live and res:
        catalog.write_results(file, res)
    return res


# ================================================================ 2) 주문 처리
def fetch_orders(cfg, *, qoo10_client=None, shopee_client=None, amazon_client=None, days=7, now=None) -> list[dict]:
    """큐텐(발송 요청 상태)·쇼피(READY_TO_SHIP)·아마존(Unshipped) 새 주문을 모은다."""
    now = now or datetime.now()
    rows = []
    if amazon_client is not None:
        after = (now - timedelta(days=days)).astimezone().strftime("%Y-%m-%dT%H:%M:%S%z")
        after = after[:-2] + ":" + after[-2:]
        for o in amazon_client.orders(after):
            rows += om.from_amazon(o, amazon_client.order_items(o["AmazonOrderId"]))
    if qoo10_client is not None:
        for r in qoo10_client.orders("2", (now - timedelta(days=days)).strftime("%Y%m%d"), now.strftime("%Y%m%d")):
            rows.append(om.from_qoo10(r))
    if shopee_client is not None:
        t_to = int(now.timestamp())
        t_from = int((now - timedelta(days=min(days, 15))).timestamp())
        for region, rc in cfg["shopee"]["regions"].items():
            if not rc.get("shop_id"):
                continue
            sns = shopee_client.order_list(rc["shop_id"], t_from, t_to)
            for o in shopee_client.order_detail(rc["shop_id"], sns) if sns else []:
                rows += om.from_shopee(o, region)
    return rows


def process_orders(orders_file, products_file, cfg, *, new_rows, buyer=None, live=False, log=print) -> list[dict]:
    """새 주문을 주문관리표에 넣고, 국내 장바구니에 담는다(결제는 하지 않음)."""
    prods = catalog.load_products(products_file) if Path(products_file).exists() else []
    om.attach_sources(new_rows, prods)
    rows, added = om.merge(om.load(orders_file), new_rows)
    log(f"새 주문 {len(added)}건 (전체 {len(rows)}건)")
    sites = set()
    for r in rows:
        if r.get("국내 주문 상태") or not r.get("국내 구매 링크") or r.get("발송 처리"):
            continue
        if buyer is None:
            log(f"  담을 것: {r['sku']} x{r['수량']} {r['상품명'][:30]} ← {r['국내 구매 링크']}")
            continue
        status = buyer.add_to_cart(r["국내 구매 링크"], int(r.get("수량") or 1), r.get("옵션") or "")
        if live:
            r["국내 주문 상태"] = status
            if status.startswith("장바구니"):
                r["국내 주문 상태"] = f"장바구니 담음 {datetime.now():%m-%d %H:%M}"
                sites.add(r["국내 사이트"])
        log(f"  {r['마켓']} {r['주문번호']} {r['sku']} x{r['수량']}: {status}")
    for s in sites:
        buyer.open_cart(s)
    om.save(orders_file, rows)  # 주문관리표는 내 PC 파일이라 시험 때도 저장
    return rows


# ================================================================ 3) 발송 처리 + 구매확정
def ship_arrived(orders_file, cfg, *, qoo10_client=None, shopee_client=None, amazon_client=None, buyer=None, live=False,
                 label_dir: Path | None = None, log=print, sleep=time.sleep) -> list[dict]:
    """'도착'에 O 표시한 줄: 마켓 발송 처리 → 국내 구매확정."""
    rows = om.load(orders_file)
    label_dir = Path(label_dir or HERE / "out" / "송장" / datetime.now().strftime("%Y%m%d"))
    shops = {r: v.get("shop_id") for r, v in cfg["shopee"]["regions"].items()}
    corp = cfg["qoo10"].get("shipping_corp", "Qxpress")
    done_orders = {}
    todo = [r for r in rows if om.is_arrived(r)]
    if not todo:
        log("'도착'에 O 표시된 주문이 없어요")
    # 같은 주문의 상품이 모두 도착해야 발송한다
    by_order = {}
    for r in rows:
        by_order.setdefault((r["마켓"], str(r["주문번호"])), []).append(r)
    for r in todo:
        k = (r["마켓"], str(r["주문번호"]))
        group = by_order[k]
        if not r.get("발송 처리"):
            if not all(om.is_arrived(x) for x in group):
                r["메모"] = "같은 주문의 다른 상품이 아직 도착 전"
                log(f"  {k[0]} {k[1]}: 다른 상품 기다림")
            elif k in done_orders:
                r["발송 처리"], r["송장번호"] = done_orders[k]
            elif not live:
                log(f"  시험: {k[0]} {k[1]} 발송 처리 예정")
            else:
                try:
                    if r["마켓"] == "쇼피":
                        shop = shops.get(r.get("나라") or "SG")
                        shopee_client.ship_order(shop, k[1])
                        tn = ""
                        for _ in range(6):
                            tn = shopee_client.tracking_number(shop, k[1])
                            if tn:
                                break
                            sleep(10)
                        if not tn:
                            raise RuntimeError("송장번호가 아직 안 나옴 — 잠시 뒤 다시 실행")
                        pdf = shopee_client.shipping_label(shop, k[1], tn)
                        label_dir.mkdir(parents=True, exist_ok=True)
                        (label_dir / f"쇼피_{k[1]}.pdf").write_bytes(pdf)
                    elif r["마켓"] == "아마존":
                        tn = str(r.get("송장번호") or "").strip()
                        if not tn:
                            raise RuntimeError("송장번호 필요(우체국 등 국제 발송 후 번호를 표에 넣기)")
                        ac = cfg["amazon"]
                        items = [{"orderItemId": str(x.get("마켓 품목번호")), "quantity": int(x.get("수량") or 1)}
                                 for x in group]
                        amazon_client.confirm_shipment(k[1], items, ac.get("carrier_code", "Other"),
                                                       ac.get("carrier_name", ""), tn,
                                                       ac.get("shipping_method", "Standard"))
                    else:
                        tn = str(r.get("송장번호") or "").strip()
                        if not tn:
                            raise RuntimeError("송장번호 필요(QSM 에서 Qxpress 라벨 출력 후 번호를 표에 넣기)")
                        qoo10_client.set_sending_info(k[1], corp, tn)
                    stamp = f"완료 {datetime.now():%m-%d %H:%M}"
                    done_orders[k] = (stamp, tn)
                    r["발송 처리"], r["송장번호"] = stamp, tn
                    log(f"  {k[0]} {k[1]} 발송 처리 완료 (송장 {tn})")
                except Exception as e:
                    r["메모"] = f"발송 처리 오류: {e}"
                    log(f"  {k[0]} {k[1]} 발송 처리 오류: {e}")
        # 구매확정: 물건이 왔으니 발송 처리와 상관없이 진행
        if not r.get("구매확정") and r.get("국내 사이트"):
            find = str(r.get("국내 주문번호") or "").strip() or str(r.get("상품명") or "")[:15]
            if buyer is None:
                log(f"  구매확정 예정: {r['국내 사이트']} {find}")
            else:
                st = buyer.confirm_purchase(r["국내 사이트"], find)
                if live:
                    r["구매확정"] = st if not st.startswith("구매확정 완료") else f"완료 {datetime.now():%m-%d}"
                log(f"  {r['국내 사이트']} {find}: {st}")
    if live:
        om.save(orders_file, rows)
        if label_dir.exists() and any(label_dir.glob("*.pdf")):
            log(f"쇼피 송장 PDF: {label_dir}")
    return rows


def load_sample_orders(path) -> list[dict]:
    """시험용 주문 JSON: {"qoo10": [...], "shopee": {"SG": [...]}, "amazon": [{...주문, "OrderItems": [...]}]}"""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    rows = [om.from_qoo10(r) for r in data.get("qoo10", [])]
    for o in data.get("amazon", []):
        rows += om.from_amazon(o, o.get("OrderItems", []))
    for region, lst in (data.get("shopee") or {}).items():
        for o in lst:
            rows += om.from_shopee(o, region)
    return rows
