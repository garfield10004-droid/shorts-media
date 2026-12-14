"""여행 상품 대기열: data/travel_queue.json 에서 다음 상품을 꺼내고, 비면 쿠팡 검색으로 자동 보충.
사람 개입 없이 돌도록 설계. 네이버 상품은 링크를 대기열에 직접 넣은 것만 사용(자동 발급 API 없음)."""
import json, os, pathlib, random, re

QUEUE = pathlib.Path("data/travel_queue.json")
DONE = pathlib.Path("data/travel_done.json")
KEYWORDS = pathlib.Path("data/travel_keywords.json")

DISCLOSURES = {
    "coupang": "이 영상은 쿠팡 파트너스 활동의 일환으로, 이에 따른 일정액의 수수료를 제공받습니다.",
    "naver": "이 영상은 네이버 쇼핑 커넥트 활동의 일환으로, 이에 따른 일정액의 수수료를 제공받습니다.",
}


def _load(p, default):
    return json.loads(p.read_text()) if p.exists() else default


def stable_id(url="", product_id=None):
    """검색마다 바뀌는 traceid 등을 빼고 상품 고유 번호로 식별."""
    m = re.search(r"[?&]itemId=(\d+)", url or "") or re.search(r"/products/(\d+)", url or "")
    if m:
        return f"coupang:{m.group(1)}"
    return f"coupang:{product_id}" if product_id else url


def _id(item):
    return stable_id(item["id"]) if str(item.get("id", "")).startswith("http") else (item.get("id") or item["name"])


def refill(search):
    """대기열이 비면 키워드를 돌려가며 쿠팡 검색 결과로 채운다. search(keyword)->[{name,price,url}]"""
    kws = _load(KEYWORDS, [])
    done = set(_load(DONE, []))
    random.shuffle(kws)
    for kw in kws:
        for r in search(kw):
            item = {"id": stable_id(r["url"], r.get("product_id")), "name": r["name"], "price": r.get("price"), "keyword": kw,
                    "link": r["url"], "partner": "coupang", "points": [], "image": r.get("image")}
            if _id(item) not in done:
                return [item]
    return []


def next_item(search=None):
    q, done = _load(QUEUE, []), set(_load(DONE, []))
    todo = [i for i in q if _id(i) not in done]
    if not todo and search:
        todo = refill(search)
        if todo:  # 대기열에 남겨 두면 실패해도 다음 날 아침 루틴이 이 상품으로 대본을 쓸 수 있다
            QUEUE.write_text(json.dumps(q + todo, ensure_ascii=False, indent=1))
    return todo[0] if todo else None


def prefetch(search):
    """대기열에 아직 안 만든 상품이 없으면 하나 채워 둔다(아침 루틴용)."""
    return next_item(search)


def mark_done(item):
    d = _load(DONE, [])
    d.append(_id(item))
    DONE.write_text(json.dumps(d, ensure_ascii=False, indent=1))
