"""쿠팡 파트너스 Open API: 키워드로 상품 검색 → 파트너스 단축 링크."""
import hashlib, hmac, os, time, requests

HOST = "https://api-gateway.coupang.com"


def _auth(method, path_query):
    ak, sk = os.environ["COUPANG_ACCESS_KEY"], os.environ["COUPANG_SECRET_KEY"]
    path, _, query = path_query.partition("?")
    signed = time.strftime("%y%m%dT%H%M%SZ", time.gmtime())
    sig = hmac.new(sk.encode(), (signed + method + path + query).encode(), hashlib.sha256).hexdigest()
    return (f"CEA algorithm=HmacSHA256, access-key={ak}, "
            f"signed-date={signed}, signature={sig}")


def product_link(keyword):
    """검색 1위 상품의 파트너스 링크. 키가 없으면 COUPANG_FALLBACK_URL 사용."""
    fallback = os.getenv("COUPANG_FALLBACK_URL", "")
    if not os.getenv("COUPANG_ACCESS_KEY"):
        return fallback, keyword
    try:
        pq = "/v2/providers/affiliate_open_api/apis/openapi/products/search?" + \
             requests.compat.urlencode({"keyword": keyword, "limit": 5})
        r = requests.get(HOST + pq, headers={"Authorization": _auth("GET", pq)}, timeout=20)
        r.raise_for_status()
        items = r.json()["data"]["productData"]
        return items[0]["productUrl"], items[0]["productName"]
    except Exception as e:  # 링크 실패해도 영상 제작은 계속
        print("coupang 실패:", e)
        return fallback, keyword


def search(keyword, limit=5):
    """키워드 검색 결과 목록 [{name, price, url}]. 키가 없거나 실패하면 빈 목록."""
    if not os.getenv("COUPANG_ACCESS_KEY"):
        return []
    try:
        pq = "/v2/providers/affiliate_open_api/apis/openapi/products/search?" + \
             requests.compat.urlencode({"keyword": keyword, "limit": limit})
        r = requests.get(HOST + pq, headers={"Authorization": _auth("GET", pq)}, timeout=20)
        r.raise_for_status()
        return [{"name": i["productName"], "price": i.get("productPrice"), "url": i["productUrl"],
                 "product_id": i.get("productId"), "image": i.get("productImage")}
                for i in r.json()["data"]["productData"]]
    except Exception as e:
        print("coupang 검색 실패:", e)
        return []


def product_info(keyword):
    """검색 1위 상품 {link, name, image, price}. 키가 없거나 실패하면 COUPANG_FALLBACK_URL."""
    r = search(keyword, limit=1)
    if r:
        return {"link": r[0]["url"], "name": r[0]["name"], "image": r[0].get("image"), "price": r[0].get("price")}
    return {"link": os.getenv("COUPANG_FALLBACK_URL", ""), "name": keyword, "image": None, "price": None}
