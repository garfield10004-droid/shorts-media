"""네이버 데이터랩(검색어 트렌드·쇼핑인사이트) 호출 — NAVER API Hub(네이버 클라우드) 방식.

2026-12: 데이터랩은 developers.naver.com 에서 빠지고 NAVER API Hub 로 옮겨 갔다.
 - 주소: https://naverapihub.apigw.ntruss.com
 - 인증 헤더: X-NCP-APIGW-API-KEY-ID (Client ID), X-NCP-APIGW-API-KEY (Client Secret)
 - 한시 무료, API별 월 5만 회, 키 하나로 두 API 모두.
키는 환경 변수 NAVER_CLIENT_ID / NAVER_CLIENT_SECRET (저장소 시크릿)에서 읽고, 절대 출력하지 않는다.

사용:
  python -m pipeline.naver_datalab check            # 연결 점검(검색어 트렌드 + 쇼핑 키워드 각 1회)
  python -m pipeline.naver_datalab trend 구두 운동화  # 최근 3개월 주간 검색어·쇼핑 트렌드
"""
from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request
from datetime import date, timedelta

BASE = "https://naverapihub.apigw.ntruss.com"
SEARCH_TREND = BASE + "/search-trend/v1/search"
SHOPPING_KEYWORDS = BASE + "/shopping/v1/category/keywords"
# 옛 developers.naver.com 방식(이미 발급된 키는 여기서 동작할 수 있음)
OLD_BASE = "https://openapi.naver.com/v1/datalab"
OLD_URL = {SEARCH_TREND: OLD_BASE + "/search", SHOPPING_KEYWORDS: OLD_BASE + "/shopping/category/keywords"}
_mode: dict = {}  # 처음 성공한 방식(hub/old)을 기억
FASHION_GOODS = "50000001"  # 쇼핑 분야: 패션잡화 (구두·가방 등)


class DatalabError(RuntimeError):
    pass


def _keys() -> tuple[str, str]:
    cid = os.environ.get("NAVER_CLIENT_ID", "").strip()
    sec = os.environ.get("NAVER_CLIENT_SECRET", "").strip()
    if not cid or not sec:
        raise DatalabError("NAVER_CLIENT_ID / NAVER_CLIENT_SECRET 이 비어 있음")
    return cid, sec


def _post(url: str, body: dict, timeout: int = 30) -> dict:
    """API Hub 먼저, 인증 실패(401/403)면 옛 openapi.naver.com 으로 다시 시도."""
    order = [_mode["m"]] if "m" in _mode else ["hub", "old"]
    errs = []
    for m in order:
        try:
            out = _post_once(m, url, body, timeout)
            _mode["m"] = m
            return out
        except DatalabError as e:
            errs.append(str(e))
            if not (str(e).startswith("HTTP 401") or str(e).startswith("HTTP 403")):
                raise
    raise DatalabError(" / ".join(errs))


def mode() -> str:
    return {"hub": "NAVER API Hub", "old": "openapi.naver.com(옛 개발자센터)"}.get(_mode.get("m", ""), "?")


def _post_once(m: str, url: str, body: dict, timeout: int) -> dict:
    cid, sec = _keys()
    if m == "hub":
        target, hdr = url, {"X-NCP-APIGW-API-KEY-ID": cid, "X-NCP-APIGW-API-KEY": sec}
    else:
        target, hdr = OLD_URL[url], {"X-Naver-Client-Id": cid, "X-Naver-Client-Secret": sec}
    req = urllib.request.Request(
        target,
        data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
        method="POST",
        headers={**hdr, "Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", "replace")[:300]
        for k in (cid, sec):  # 혹시 응답에 키가 섞여도 지운다
            detail = detail.replace(k, "***")
        raise DatalabError(f"HTTP {e.code} ({m}): {detail}") from None


def _range(days: int) -> tuple[str, str]:
    end = date.today() - timedelta(days=1)
    return (end - timedelta(days=days)).isoformat(), end.isoformat()


def search_trend(keywords: list[str], days: int = 90, time_unit: str = "week") -> dict:
    """키워드마다 한 그룹. 값은 기간 중 최고점=100 인 상대값."""
    start, end = _range(days)
    groups = [{"groupName": k, "keywords": [k]} for k in keywords[:5]]
    return _post(SEARCH_TREND, {"startDate": start, "endDate": end,
                                "timeUnit": time_unit, "keywordGroups": groups})


def shopping_keywords(keywords: list[str], category: str = FASHION_GOODS,
                      days: int = 90, time_unit: str = "week") -> dict:
    """쇼핑 분야 안에서 키워드별 클릭 트렌드(상대값)."""
    start, end = _range(days)
    kw = [{"name": k, "param": [k]} for k in keywords[:5]]
    return _post(SHOPPING_KEYWORDS, {"startDate": start, "endDate": end,
                                     "timeUnit": time_unit, "category": category, "keyword": kw})


def summarize(resp: dict) -> list[str]:
    """그룹마다 '이름: 마지막 값 (평균)' 한 줄."""
    out = []
    for g in resp.get("results", []):
        vals = [d.get("ratio", 0) for d in g.get("data", [])]
        if vals:
            out.append(f"{g.get('title')}: 최근 {vals[-1]:.1f} / 평균 {sum(vals)/len(vals):.1f} ({len(vals)}개)")
        else:
            out.append(f"{g.get('title')}: 데이터 없음")
    return out


def main(argv: list[str]) -> int:
    cmd = argv[0] if argv else "check"
    try:
        if cmd == "check":
            print("[검색어 트렌드]")
            print("\n".join(summarize(search_trend(["여성구두", "메리제인"]))))
            print("[쇼핑인사이트 키워드, 패션잡화]")
            print("\n".join(summarize(shopping_keywords(["여성구두", "메리제인"]))))
            print(f"OK: 데이터랩 연결 정상 ({mode()})")
        elif cmd == "trend":
            kws = argv[1:] or ["여성구두"]
            print("[검색어 트렌드]")
            print("\n".join(summarize(search_trend(kws))))
            print("[쇼핑인사이트 키워드, 패션잡화]")
            print("\n".join(summarize(shopping_keywords(kws))))
        else:
            print(__doc__)
            return 2
    except DatalabError as e:
        print(f"실패: {e}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
