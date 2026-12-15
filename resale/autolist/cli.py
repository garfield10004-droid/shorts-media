"""해외 리셀 통합 프로그램 (큐텐 재팬·쇼피).

그냥 `python resale/run.py` 로 실행하면 메뉴가 나와요:
  1) 상품 수집 + 등록      2) 주문 수집 + 국내 주문(장바구니)
  3) 도착 → 발송 처리 + 구매확정      4) 가격표 보기

명령으로 바로 실행할 수도 있어요 (--live 가 없으면 시험만 하고 아무것도 보내지 않음):
  python resale/run.py register 링크1 링크2 …   [--file links.txt] [--search 검색어] [--live]
  python resale/run.py orders                    [--sample 주문.json] [--live]
  python resale/run.py ship                      [--live]

개별 기능:

  python resale/run.py price   목록.xlsx                 # 마켓별 등록가·이익 표
  python resale/run.py collect 목록.xlsx 링크1 링크2 …    # 쿠팡·네이버 상품을 목록에 추가 (PC)
  python resale/run.py collect 목록.xlsx --file links.txt
  python resale/run.py collect 목록.xlsx --search "허니버터아몬드" --limit 5
  python resale/run.py upload  목록.xlsx                 # 시험(아무것도 안 보냄) → out/ 에 보낼 내용
  python resale/run.py upload  목록.xlsx --live          # 실제 등록 (키 받은 뒤, 지니 님 결정 후)
  python resale/run.py export  목록.xlsx                 # 마켓별 CSV (엑셀 일괄등록에 옮겨 붙이기용)
  python resale/run.py qoo10-key                         # 큐텐 판매 인증키 발급 → settings.json 저장
  python resale/run.py qoo10-lookup                      # 큐텐 카테고리·배송 설정 번호 저장
  python resale/run.py shopee-auth-url                   # 쇼피 권한 승인 주소
  python resale/run.py shopee-token CODE                 # 승인 후 받은 code 로 토큰 저장
  python resale/run.py shopee-lookup                     # 쇼피 상점 번호·카테고리 저장
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

from . import catalog, settings
from .pricing import compute

HERE = Path(__file__).resolve().parent.parent


def cmd_price(a, cfg):
    pricing = catalog.load_pricing(a.file)
    prods = catalog.load_products(a.file)
    print(f"마진 {pricing.default_margin:.0%} 기본, 국내 배송비 기본 {pricing.domestic_shipping_krw:,.0f}원, "
          f"포장·발송 {pricing.packing_krw:,.0f}원")
    print(f"{'sku':6} {'국내가':>8} {'큐텐(엔)':>9} {'이익':>8} {'쇼피(SGD)':>10} {'이익':>8} "
          f"{'아마존(USD)':>11} {'이익':>8}  상품")
    for p in prods:
        if not p.price_krw:
            print(f"{p.sku:6} {'-':>8}  국내가 없음  {p.name_ko}")
            continue
        qq = compute("qoo10", p.price_krw, p.weight_g or 0, pricing, p.margin, p.domestic_ship)
        ss = compute("shopee", p.price_krw, p.weight_g or 0, pricing, p.margin, p.domestic_ship)
        try:
            aa = compute("amazon", p.price_krw, p.weight_g or 0, pricing, p.margin, p.domestic_ship)
            am = f"{aa.price:11.2f} {aa.profit_krw:8,.0f}"
        except Exception:
            am = f"{'-':>11} {'-':>8}"
        print(f"{p.sku:6} {p.price_krw:8,.0f} {qq.price:9,.0f} {qq.profit_krw:8,.0f} {ss.price:10.1f} "
              f"{ss.profit_krw:8,.0f} {am}  {p.name_ko[:30]}")


def cmd_collect(a, cfg):
    from . import collect
    links = list(a.links)
    if a.file_links:
        links += [ln.strip() for ln in Path(a.file_links).read_text(encoding="utf-8").splitlines()
                  if ln.strip().startswith("http")]
    if a.search:
        links += collect.coupang_search_links(a.search, a.limit, a.profile)
    if not links:
        print("링크가 없어요")
        return 1
    existing = [p.sku for p in catalog.load_products(a.file)] if Path(a.file).exists() else []
    known = {p.source_url for p in catalog.load_products(a.file)} if Path(a.file).exists() else set()
    new = []
    for url in links:
        if url in known:
            print(f"이미 있음: {url}")
            continue
        try:
            html = collect.fetch(url, mode=a.mode, profile_dir=a.profile)
            info = collect.parse_product(url, html)
        except Exception as e:
            print(f"못 읽음: {url} ({e})")
            continue
        if not info["name"]:
            print(f"상품명을 못 찾음(막혔을 수 있음): {url}")
            continue
        sku = catalog.next_sku(existing + [p.sku for p in new])
        prod = collect.to_product(info, sku, cfg["default_weight_g"], cfg["upload_flags"])
        if a.translate:
            from .translate import fill_titles
            fill_titles(prod)
        new.append(prod)
        price = f"{info['price']:,.0f}원" if info["price"] else "가격 ?"
        print(f"{sku} {price} 사진 {len(info['images'])}장  {info['name'][:40]}")
    if new:
        catalog.append_products(a.file, new)
        print(f"{len(new)}개를 '{catalog.LIST_SHEET}' 시트에 추가했어요: {a.file}")
    return 0


def cmd_upload(a, cfg):
    from . import uploader
    pricing = catalog.load_pricing(a.file)
    prods = catalog.load_products(a.file)
    markets = ("qoo10", "shopee", "amazon") if a.market == "all" else (a.market,)
    if a.live:
        print("실제 등록 모드: 마켓에 상품이 올라가요.")
    res = uploader.run(prods, pricing, cfg, markets=markets, live=a.live,
                       only=set(a.sku) if a.sku else None, limit=a.limit)
    for sku, txt in res.items():
        print(f"{sku}: {txt}")
    if a.live:
        catalog.write_results(a.file, res)
        print("등록 결과를 목록의 '등록 결과' 칸에 적었어요 (원본은 backup/ 에).")
    else:
        print(f"시험만 했어요. 보낼 내용은 {uploader.OUT} 아래 dryrun_* 폴더에 있어요.")
    return 0


def cmd_export(a, cfg):
    pricing = catalog.load_pricing(a.file)
    prods = catalog.load_products(a.file)
    out = HERE / "out"
    out.mkdir(exist_ok=True)
    qrows, srows = [], []
    for p in prods:
        if not p.price_krw:
            continue
        cat = cfg["categories"].get(p.category, {})
        if p.upload.get("qoo10"):
            r = compute("qoo10", p.price_krw, p.weight_g or 0, pricing, p.margin, p.domestic_ship)
            qrows.append({"SellerCode": p.sku, "ItemTitle": p.title_ja or p.name_ko, "SecondSubCat": cat.get("qoo10_category", ""),
                          "ItemPrice": int(r.price), "ItemQty": p.stock, "StandardImage": p.main_image,
                          "Weight(kg)": round((p.weight_g or 0) / 1000, 2), "ShippingNo": cfg["qoo10"].get("shipping_no", ""),
                          "ProductionPlace": "韓国", "이익(원)": round(r.profit_krw), "국내 구매 링크": p.source_url})
        if p.upload.get("shopee"):
            r = compute("shopee", p.price_krw, p.weight_g or 0, pricing, p.margin, p.domestic_ship)
            srows.append({"SKU": p.sku, "Product Name": p.title_en or p.name_ko, "Category": cat.get("shopee_category_id", ""),
                          "Price(SGD)": r.price, "Stock": p.stock, "Weight(kg)": round((p.weight_g or 0) / 1000, 3),
                          "Images": " ".join(p.images[:9]), "이익(원)": round(r.profit_krw), "국내 구매 링크": p.source_url})
    for name, rows in (("큐텐_등록목록.csv", qrows), ("쇼피_등록목록.csv", srows)):
        if rows:
            with open(out / name, "w", newline="", encoding="utf-8-sig") as f:
                w = csv.DictWriter(f, fieldnames=list(rows[0]))
                w.writeheader()
                w.writerows(rows)
            print(f"{out / name}: {len(rows)}개")
    return 0


def cmd_qoo10_key(a, cfg):
    from .qoo10 import Qoo10Client
    qc = cfg["qoo10"]
    if not (qc["api_key"] and qc["user_id"] and qc["password"]):
        print("settings.json 에 qoo10.api_key, user_id, password 를 먼저 넣어 주세요")
        return 1
    key = Qoo10Client(qc["api_key"]).create_cert_key(qc["user_id"], qc["password"])
    settings.save_keys(cfg, "qoo10", {"cert_key": key})
    print("큐텐 판매 인증키를 settings.json 에 저장했어요 (최대 1년 유효).")
    return 0


def cmd_qoo10_lookup(a, cfg):
    from .qoo10 import Qoo10Client
    c = Qoo10Client(cfg["qoo10"]["api_key"], cfg["qoo10"]["cert_key"])
    out = HERE / "out"
    out.mkdir(exist_ok=True)
    (out / "qoo10_categories.json").write_text(json.dumps(c.categories(), ensure_ascii=False, indent=1), encoding="utf-8")
    (out / "qoo10_delivery.json").write_text(json.dumps(c.delivery_groups(), ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{out}/qoo10_categories.json, qoo10_delivery.json 에 저장했어요. "
          "settings.json 의 categories.*.qoo10_category 와 qoo10.shipping_no 에 번호를 넣어 주세요.")
    return 0


def _shopee(cfg):
    from .shopee import ShopeeClient
    s = cfg["shopee"]
    return ShopeeClient(s["partner_id"], s["partner_key"], s["merchant_id"], s["access_token"], s["refresh_token"],
                        host=s["host"])


def cmd_shopee_auth_url(a, cfg):
    print(_shopee(cfg).auth_url(cfg["shopee"]["redirect_url"]))
    print("이 주소를 열어 쇼피 메인 계정으로 승인하면, 돌아온 주소 끝에 code=… 와 main_account_id=… 가 붙어요.")
    return 0


def cmd_shopee_token(a, cfg):
    c = _shopee(cfg)
    main_id = a.main_account_id or cfg["shopee"]["main_account_id"]
    res = c.get_token(a.code, main_id)
    settings.save_keys(cfg, "shopee", {"access_token": c.access_token, "refresh_token": c.refresh_token,
                                       "merchant_id": str(c.merchant_id), "main_account_id": str(main_id)})
    print(f"토큰 저장 완료 (merchant {c.merchant_id}, 상점 {res.get('shop_id_list')})")
    return 0


def cmd_shopee_lookup(a, cfg):
    c = _shopee(cfg)
    c.refresh()
    settings.save_keys(cfg, "shopee", {"access_token": c.access_token, "refresh_token": c.refresh_token})
    out = HERE / "out"
    out.mkdir(exist_ok=True)
    (out / "shopee_shops.json").write_text(json.dumps(c.shops(), ensure_ascii=False, indent=1), encoding="utf-8")
    (out / "shopee_categories.json").write_text(json.dumps(c.categories(), ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{out}/shopee_shops.json, shopee_categories.json 에 저장했어요. "
          "settings.json 의 shopee.regions.SG.shop_id 와 categories.*.shopee_category_id 를 채워 주세요.")
    return 0


# ============================================================ 세 흐름 (한 프로그램)
def _file(cfg, kind, given=None) -> Path:
    p = Path(given or cfg["files"][kind])
    return p if p.is_absolute() else HERE / p


def _profile(cfg) -> str:
    p = Path(cfg["chrome_profile"])
    return str(p if p.is_absolute() else HERE / p)


def _qoo10_client(cfg):
    from .qoo10 import Qoo10Client
    q = cfg["qoo10"]
    return Qoo10Client(q["api_key"], q["cert_key"]) if q["cert_key"] else None


def _shopee_client(cfg):
    s = cfg["shopee"]
    if not (s["partner_id"] and s["access_token"]):
        return None
    c = _shopee(cfg)
    c.refresh()
    settings.save_keys(cfg, "shopee", {"access_token": c.access_token, "refresh_token": c.refresh_token})
    return c


def _amazon_client(cfg):
    a = cfg["amazon"]
    if not (a["client_id"] and a["refresh_token"]):
        return None
    from .uploader import amazon_from_cfg
    return amazon_from_cfg(cfg)


def cmd_amazon_find(a, cfg):
    """상품목록에서 ASIN 이 빈 상품을 아마존 미국에서 찾아 후보를 보여 주고, --save 면 첫 후보를 적는다."""
    c = _amazon_client(cfg)
    if c is None:
        print("settings.json 에 amazon.client_id / client_secret / refresh_token 을 먼저 넣어 주세요")
        return 1
    file = _file(cfg, "products", a.products)
    found = {}
    for p in catalog.load_products(file):
        if p.asin or (a.sku and p.sku not in a.sku):
            continue
        q = p.title_en.split("|")[0].strip() if p.title_en else p.name_ko
        cands = c.find_asin(q, 3)
        print(f"{p.sku} {q[:50]}")
        for x in cands:
            print(f"     {x['asin']}  {x['brand'][:15]:15} {x['title'][:60]}")
        if cands:
            found[p.sku] = cands[0]["asin"]
    if a.save and found:
        catalog.write_column(file, "asin", found)
        print(f"첫 후보 ASIN 을 '아마존 ASIN' 칸에 적었어요. 용량·구성이 맞는지 꼭 확인해 주세요: {file}")
    return 0


def _buyer(cfg, live):
    if not live:
        return None
    from .domestic import Buyer
    return Buyer(_profile(cfg))


def cmd_register(a, cfg):
    from . import collect, flows
    links = list(a.links)
    if a.file_links:
        links += [ln.strip() for ln in Path(a.file_links).read_text(encoding="utf-8").splitlines()
                  if ln.strip().startswith("http")]
    if a.search:
        links += collect.coupang_search_links(a.search, a.limit, _profile(cfg))
    if not links:
        print("링크가 없어요")
        return 1
    file = _file(cfg, "products", a.products)
    if a.live:
        print("실제 등록 모드: 마켓에 상품이 올라가요.")
    res = flows.register(file, links, cfg, live=a.live, translate=a.translate, mode=a.mode, profile=_profile(cfg))
    for sku, txt in res.items():
        print(f"{sku}: {txt}")
    print(f"상품 목록: {file}")
    if not a.live:
        print("시험만 했어요(마켓에는 안 보냄). 보낼 내용은 out/dryrun_* 폴더에 있어요.")
    return 0


def cmd_orders(a, cfg):
    from . import flows
    orders_file = _file(cfg, "orders", a.orders)
    if a.sample:
        new = flows.load_sample_orders(a.sample)
        if not a.orders:
            orders_file = HERE / "out" / "시험_주문관리.xlsx"
            orders_file.parent.mkdir(exist_ok=True)
    else:
        q, s, am = _qoo10_client(cfg), _shopee_client(cfg), _amazon_client(cfg)
        if q is None and s is None and am is None:
            print("마켓 키가 아직 없어요. 시험하려면 --sample 주문.json 을 주세요.")
            return 1
        new = flows.fetch_orders(cfg, qoo10_client=q, shopee_client=s, amazon_client=am,
                                 days=a.days or cfg["order_days"])
    buyer = _buyer(cfg, a.live)
    try:
        flows.process_orders(orders_file, _file(cfg, "products", a.products), cfg, new_rows=new,
                             buyer=buyer, live=a.live)
    finally:
        if buyer:
            print("장바구니를 열어 뒀어요. 결제는 직접 눌러 주세요.")
            buyer.close(keep_open=True)
    print(f"주문관리표: {orders_file}")
    if not a.live:
        print("시험이라 장바구니에는 안 담았어요. 담으려면 --live")
    return 0


def cmd_ship(a, cfg):
    from . import flows
    orders_file = _file(cfg, "orders", a.orders)
    if not orders_file.exists():
        print(f"주문관리표가 없어요: {orders_file}")
        return 1
    q = s = am = None
    if a.live:
        q, s, am = _qoo10_client(cfg), _shopee_client(cfg), _amazon_client(cfg)
    buyer = _buyer(cfg, a.live)
    try:
        flows.ship_arrived(orders_file, cfg, qoo10_client=q, shopee_client=s, amazon_client=am, buyer=buyer,
                           live=a.live)
    finally:
        if buyer:
            buyer.close()
    if not a.live:
        print("시험이라 아무것도 처리하지 않았어요. 실제로 하려면 --live")
    return 0


MENU = """
해외 리셀 프로그램
 1) 상품 수집 + 등록 (쿠팡·네이버 링크 → 큐텐·쇼피·아마존)
 2) 주문 수집 + 국내 주문 (장바구니까지, 결제는 직접)
 3) 도착 확인 → 발송 처리 + 구매확정
 4) 가격표 보기
 0) 끝내기
"""


def menu(cfg, inp=input):
    while True:
        print(MENU)
        ch = inp("번호: ").strip()
        if ch in ("0", "q", ""):
            return 0
        live = ch in "123" and inp("실제로 할까요? (y = 실제, 그냥 Enter = 시험): ").strip().lower() == "y"
        if ch == "1":
            raw = inp("쿠팡·네이버 링크(여러 개는 띄어쓰기) 또는 '검색:검색어': ").strip()
            argv = ["register"] + (["--search", raw[3:].strip()] if raw.startswith("검색:") else raw.split())
        elif ch == "2":
            argv = ["orders"]
        elif ch == "3":
            argv = ["ship"]
        elif ch == "4":
            argv = ["price", str(_file(cfg, "products"))]
        else:
            continue
        if live:
            argv.append("--live")
        try:
            main(argv, cfg=cfg)
        except Exception as e:
            print(f"오류: {e}")


def main(argv=None, cfg=None):
    argv = sys.argv[1:] if argv is None else argv
    ap = argparse.ArgumentParser(prog="run.py", description="해외 리셀 통합 프로그램 (큐텐 재팬·쇼피·아마존 미국)")
    ap.add_argument("--settings", default=None, help="settings.json 경로")
    sub = ap.add_subparsers(dest="cmd")

    s = sub.add_parser("register", help="상품 수집 + 등록")
    s.add_argument("links", nargs="*")
    s.add_argument("--file", dest="file_links", help="링크를 한 줄에 하나씩 적은 파일")
    s.add_argument("--search")
    s.add_argument("--limit", type=int, default=10)
    s.add_argument("--products", help="상품목록 엑셀 (기본: settings 의 files.products)")
    s.add_argument("--mode", default="auto", choices=["auto", "requests", "browser"])
    s.add_argument("--translate", action="store_true", help="Claude API 로 영어·일본어 제목 채우기")
    s.add_argument("--live", action="store_true")
    s = sub.add_parser("orders", help="주문 수집 + 국내 주문(장바구니)")
    s.add_argument("--sample", help="시험용 주문 JSON")
    s.add_argument("--days", type=int)
    s.add_argument("--orders", help="주문관리 엑셀")
    s.add_argument("--products", help="상품목록 엑셀")
    s.add_argument("--live", action="store_true")
    s = sub.add_parser("ship", help="도착 → 발송 처리 + 구매확정")
    s.add_argument("--orders", help="주문관리 엑셀")
    s.add_argument("--live", action="store_true")

    s = sub.add_parser("price")
    s.add_argument("file")
    s = sub.add_parser("collect")
    s.add_argument("file")
    s.add_argument("links", nargs="*")
    s.add_argument("--file", dest="file_links")
    s.add_argument("--search")
    s.add_argument("--limit", type=int, default=10)
    s.add_argument("--mode", default="auto", choices=["auto", "requests", "browser"])
    s.add_argument("--profile", default=str(HERE / "state" / "chrome-profile"))
    s.add_argument("--translate", action="store_true", help="Claude API 로 영어·일본어 제목 채우기")
    s = sub.add_parser("upload")
    s.add_argument("file")
    s.add_argument("--market", default="all", choices=["all", "qoo10", "shopee", "amazon"])
    s.add_argument("--live", action="store_true", help="실제 등록 (없으면 시험)")
    s.add_argument("--sku", nargs="*")
    s.add_argument("--limit", type=int)
    s = sub.add_parser("export")
    s.add_argument("file")
    sub.add_parser("qoo10-key")
    sub.add_parser("qoo10-lookup")
    sub.add_parser("shopee-auth-url")
    s = sub.add_parser("shopee-token")
    s.add_argument("code")
    s.add_argument("--main-account-id", dest="main_account_id")
    sub.add_parser("shopee-lookup")
    s = sub.add_parser("amazon-find", help="아마존 미국에서 상품 번호(ASIN) 찾기")
    s.add_argument("--products")
    s.add_argument("--sku", nargs="*")
    s.add_argument("--save", action="store_true", help="첫 후보를 '아마존 ASIN' 칸에 적기")

    a = ap.parse_args(argv)
    cfg = cfg or settings.load(a.settings)
    if not a.cmd:
        return menu(cfg)
    fn = {"register": cmd_register, "orders": cmd_orders, "ship": cmd_ship,
          "price": cmd_price, "collect": cmd_collect, "upload": cmd_upload, "export": cmd_export,
          "qoo10-key": cmd_qoo10_key, "qoo10-lookup": cmd_qoo10_lookup, "shopee-auth-url": cmd_shopee_auth_url,
          "shopee-token": cmd_shopee_token, "shopee-lookup": cmd_shopee_lookup,
          "amazon-find": cmd_amazon_find}[a.cmd]
    return fn(a, cfg) or 0


if __name__ == "__main__":
    sys.exit(main())
