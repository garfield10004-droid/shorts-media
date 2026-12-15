"""쿠팡·네이버(스마트스토어) 상품 페이지에서 상품명·가격·사진·옵션을 모은다.

지니 님 PC에서 돌리는 것이 기본이다. 쿠팡·네이버는 클라우드 서버 접속을 자주 막기 때문에
1) 일반 요청(requests)으로 먼저 시도하고
2) 막히면 PC의 크롬 창(Playwright)으로 열어서 읽는다(`--browser`).
페이지 구조가 바뀌어도 버티도록 여러 방법(JSON-LD, 네이버 상태 데이터, og 메타, 화면 글자)을 차례로 쓴다.
"""
from __future__ import annotations

import html as htmllib
import json
import re
import time
from html.parser import HTMLParser
from urllib.parse import urljoin, urlparse

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")
BLOCK_WORDS = ("Access Denied", "접근이 차단", "비정상적인 접근", "captcha", "보안 확인")

COSMETIC_WORDS = ("토너", "세럼", "앰플", "크림", "로션", "선크림", "선스틱", "에센스", "마스크", "패드", "클렌징",
                  "립", "쿠션", "파운데이션", "스킨", "미스트", "화장")


def site_of(url: str) -> str:
    host = urlparse(url).netloc.lower()
    if "coupang.com" in host:
        return "쿠팡"
    if "naver.com" in host:
        return "네이버"
    return host or "기타"


# ------------------------------------------------------------------ 가져오기

def fetch_requests(url: str, timeout: int = 20) -> str:
    import requests
    r = requests.get(url, timeout=timeout, headers={
        "User-Agent": UA, "Accept-Language": "ko-KR,ko;q=0.9",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    })
    r.raise_for_status()
    return r.text


def fetch_browser(url: str, profile_dir: str | None = None, wait_s: float = 4.0, headless: bool = False) -> str:
    """PC에서 크롬 창으로 연다. profile_dir 를 주면 로그인·보안 확인 상태가 유지된다."""
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        if profile_dir:
            ctx = p.chromium.launch_persistent_context(profile_dir, headless=headless, locale="ko-KR",
                                                       user_agent=UA, channel="chrome")
        else:
            browser = p.chromium.launch(headless=headless, channel="chrome")
            ctx = browser.new_context(locale="ko-KR", user_agent=UA)
        page = ctx.new_page()
        page.goto(url, wait_until="domcontentloaded", timeout=60000)
        time.sleep(wait_s)
        html = page.content()
        ctx.close()
        return html


def looks_blocked(html: str) -> bool:
    head = html[:5000]
    return len(html) < 2000 or any(w.lower() in head.lower() for w in BLOCK_WORDS)


def fetch(url: str, mode: str = "auto", profile_dir: str | None = None) -> str:
    """mode: auto(요청 → 막히면 브라우저) / requests / browser"""
    if mode in ("auto", "requests"):
        try:
            html = fetch_requests(url)
            if not looks_blocked(html) or mode == "requests":
                return html
        except Exception:
            if mode == "requests":
                raise
    return fetch_browser(url, profile_dir=profile_dir)


# ------------------------------------------------------------------ 읽기

class _MetaParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.meta = {}
        self.jsonld = []
        self._in_ld = False
        self._buf = []
        self.imgs = []
        self.texts = {}       # class 이름 일부 → 글자
        self._cls_stack = []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "meta":
            k = a.get("property") or a.get("name") or a.get("itemprop")
            if k and a.get("content") is not None:
                self.meta.setdefault(k.lower(), a["content"])
        elif tag == "script" and (a.get("type") or "").lower() == "application/ld+json":
            self._in_ld, self._buf = True, []
        elif tag == "img":
            src = a.get("data-src") or a.get("src") or ""
            cls = a.get("class") or ""
            if src and ("prod-image" in cls or "twc-" in cls or "image" in cls):
                self.imgs.append(src)
        cls = a.get("class") or ""
        self._cls_stack.append(cls)

    def handle_endtag(self, tag):
        if tag == "script" and self._in_ld:
            self._in_ld = False
            raw = "".join(self._buf).strip()
            try:
                self.jsonld.append(json.loads(raw))
            except Exception:
                pass
        if self._cls_stack:
            self._cls_stack.pop()

    def handle_data(self, data):
        if self._in_ld:
            self._buf.append(data)
            return
        cls = self._cls_stack[-1] if self._cls_stack else ""
        t = data.strip()
        if t and cls:
            for key in ("prod-buy-header__title", "product-title", "total-price", "final-price-amount",
                        "prod-brand-name", "price-amount", "brand-name", "twc-text-[20px]"):
                if key in cls:
                    self.texts.setdefault(key, t)


def _price(v) -> float | None:
    if v is None:
        return None
    if isinstance(v, (int, float)):
        return float(v) if v > 0 else None
    m = re.search(r"\d[\d,]*", str(v))
    if not m:
        return None
    n = float(m.group().replace(",", ""))
    return n if n > 0 else None


def _walk(o):
    if isinstance(o, dict):
        yield o
        for v in o.values():
            yield from _walk(v)
    elif isinstance(o, list):
        for v in o:
            yield from _walk(v)


def _from_jsonld(blocks) -> dict:
    for b in blocks:
        for d in _walk(b):
            t = d.get("@type")
            if t == "Product" or (isinstance(t, list) and "Product" in t):
                offers = d.get("offers") or {}
                if isinstance(offers, list):
                    offers = offers[0] if offers else {}
                price = _price(offers.get("price") or offers.get("lowPrice"))
                img = d.get("image")
                imgs = img if isinstance(img, list) else ([img] if img else [])
                imgs = [i.get("url") if isinstance(i, dict) else i for i in imgs]
                brand = d.get("brand")
                if isinstance(brand, dict):
                    brand = brand.get("name")
                return {"name": d.get("name"), "price": price, "images": [i for i in imgs if i],
                        "brand": brand or ""}
    return {}


def _from_naver_state(html: str) -> dict:
    """스마트스토어의 window.__PRELOADED_STATE__ 에서 상품 정보."""
    m = re.search(r"window\.__PRELOADED_STATE__\s*=\s*(\{.*?\})\s*</script>", html, re.S)
    if not m:
        return {}
    try:
        state = json.loads(m.group(1))
    except Exception:
        return {}
    best = None
    for d in _walk(state):
        if "salePrice" in d and ("name" in d or "dispName" in d):
            best = d
            break
    if not best:
        return {}
    price = None
    bv = best.get("benefitsView") or {}
    for k in ("discountedSalePrice", "mobileDiscountedSalePrice"):
        price = price or _price(bv.get(k))
    price = price or _price(best.get("discountedSalePrice")) or _price(best.get("salePrice"))
    imgs = [i.get("url") for i in (best.get("productImages") or []) if isinstance(i, dict) and i.get("url")]
    opt_name, opt_vals = "", []
    combos = best.get("optionCombinations") or []
    groups = best.get("optionCombinationGroupNames") or {}
    if combos:
        opt_name = groups.get("optionGroupName1", "") if isinstance(groups, dict) else ""
        for c in combos:
            parts = [c.get(f"optionName{i}") for i in (1, 2, 3) if c.get(f"optionName{i}")]
            if parts:
                opt_vals.append(" / ".join(parts))
    brand = ""
    nb = best.get("naverShoppingSearchInfo") or {}
    brand = nb.get("brandName") or nb.get("manufacturerName") or ""
    ship = None
    di = best.get("productDeliveryInfo") or {}
    fee = di.get("deliveryFee") or {}
    if isinstance(fee, dict):
        ship = _price(fee.get("baseFee"))
    return {"name": best.get("dispName") or best.get("name"), "price": price, "images": imgs,
            "brand": brand, "option_name": opt_name, "option_values": opt_vals, "ship": ship}


def guess_category(name: str) -> str:
    return "화장품" if any(w in name for w in COSMETIC_WORDS) else "식품"


def parse_product(url: str, html: str) -> dict:
    """페이지 HTML → {name, price, images, brand, option_name, option_values, source, ship}"""
    p = _MetaParser()
    try:
        p.feed(html)
    except Exception:
        pass
    info = {}
    if "naver.com" in url:
        info = _from_naver_state(html)
    ld = _from_jsonld(p.jsonld)
    for k, v in ld.items():
        if not info.get(k):
            info[k] = v
    meta = p.meta
    if not info.get("name"):
        info["name"] = (p.texts.get("prod-buy-header__title") or p.texts.get("product-title")
                        or meta.get("og:title") or "")
    if not info.get("price"):
        info["price"] = (_price(meta.get("product:price:amount")) or _price(p.texts.get("final-price-amount"))
                         or _price(p.texts.get("total-price")) or _price(p.texts.get("price-amount")))
    if not info.get("images"):
        imgs = [meta.get("og:image")] if meta.get("og:image") else []
        imgs += p.imgs
        info["images"] = imgs
    if not info.get("brand"):
        info["brand"] = p.texts.get("prod-brand-name") or p.texts.get("brand-name") or ""
    # 정리
    name = htmllib.unescape(info.get("name") or "")
    name = re.sub(r"\s*[-|:]\s*(쿠팡!?|네이버.*|스마트스토어.*)$", "", name).strip()
    imgs, seen = [], set()
    for u in info.get("images") or []:
        if not u:
            continue
        u = urljoin(url, "https:" + u if u.startswith("//") else u)
        u = re.sub(r"/thumbnails/remote/\d+x\d+ex/image/", "/thumbnails/remote/1000x1000ex/image/", u)
        if u not in seen:
            seen.add(u)
            imgs.append(u)
    return {"name": name, "price": info.get("price"), "images": imgs[:9], "brand": htmllib.unescape(info.get("brand") or ""),
            "option_name": info.get("option_name", ""), "option_values": info.get("option_values", []),
            "ship": info.get("ship"), "source": site_of(url), "url": url}


def coupang_search_links(keyword: str, limit: int = 10, profile_dir: str | None = None) -> list[str]:
    """쿠팡 검색 결과 첫 페이지의 상품 링크(PC 브라우저로)."""
    from urllib.parse import quote
    html = fetch(f"https://www.coupang.com/np/search?q={quote(keyword)}", mode="browser", profile_dir=profile_dir)
    links = []
    for m in re.finditer(r'href="(/vp/products/\d+[^"]*)"', html):
        u = "https://www.coupang.com" + htmllib.unescape(m.group(1)).split("&")[0]
        if u not in links:
            links.append(u)
        if len(links) >= limit:
            break
    return links


def to_product(info: dict, sku: str, weights: dict, default_flags: dict):
    from .catalog import Product
    name = info["name"]
    cat = guess_category(name)
    memo = []
    if not info.get("price"):
        memo.append("가격 못 읽음")
    if not info.get("images"):
        memo.append("사진 못 읽음")
    memo.append(f"무게 {cat} 기본값")
    if info.get("option_values"):
        memo.append("옵션 상품: 첫 버전은 옵션 없이 대표가로 등록")
    imgs = info.get("images") or []
    return Product(
        sku=sku, name_ko=name, category=cat, brand=info.get("brand", ""), source=info["source"],
        source_url=info["url"], price_krw=info.get("price"), weight_g=weights.get(cat, 500),
        main_image=imgs[0] if imgs else "", extra_images=imgs[1:], option_name=info.get("option_name", ""),
        option_values=info.get("option_values", []), upload=dict(default_flags),
        domestic_ship=0, memo=", ".join(memo),
    )
