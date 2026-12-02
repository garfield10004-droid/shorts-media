"""Blogger 글 봇: 기존 글 제목을 읽어 중복 없이 다음 글을 쓰고 자동 발행.
필요 시크릿: ANTHROPIC_API_KEY, BLOGGER_BLOG_ID, BLOG_CLIENT_ID, BLOG_CLIENT_SECRET, BLOG_REFRESH_TOKEN
옵션: BLOG_LANG(기본 ko), BLOG_DRAFT=true(초안으로만 저장), BLOG_THEMES(쉼표로 구분한 주제 힌트)"""
import json, os, re, html
import requests

API = "https://www.googleapis.com/blogger/v3/blogs"
DEFAULT_THEMES = "교통·이동 팁, 숙소 고르는 법, 계절별 명소, 지역별 1일 코스, 현지 음식, 여행 준비물, 비용 절약"

PROMPT = """너는 한국 여행 정보 블로그 작가다. 이미 발행된 글 제목:
{titles}

블로그에서 쓰고 있는 라벨: {labels}

위와 겹치지 않는 새 글 1편을 쓴다. 주제 힌트: {themes}
규칙:
- 언어: {lang}. (기존 제목이 있으면 그 언어와 말투를 따른다)
- 확실한 일반 정보 위주. 가격·운영시간·운행 정보처럼 바뀌는 사실은 단정하지 말고 '방문 전 공식 사이트에서 확인' 문구를 넣어라. 지어낸 후기·통계 금지.
- 구조: 도입(독자의 고민) → h2 소제목 3~5개(각 2~3문단 또는 목록) → 요약 → 방문 전 확인 안내.
- 분량: 한국어면 1,200~1,800자, 영어면 700~1,100 words. 검색 의도에 맞는 제목(영어 70자, 한국어 40자 이내).
- HTML은 h2, p, ul, li, strong 만 사용. 스크립트·스타일·이미지 금지.
- labels: 위 '쓰고 있는 라벨'에서 1~3개를 고른다. 맞는 게 전혀 없을 때만 새 라벨 1개를 쓸 수 있다.
- image_query: 대표 사진을 찾을 영어 검색어 2~4단어(구체적인 장소·사물, 예: seoul subway station).
JSON만 출력: {{"title":"...","html":"...","labels":["..."],"image_query":"..."}}"""

ALLOWED = re.compile(r"</?(?:h2|p|ul|ol|li|strong|em|br)\s*/?>", re.I)


def token():
    j = requests.post("https://oauth2.googleapis.com/token", data={
        "client_id": os.environ["BLOG_CLIENT_ID"].strip(), "client_secret": os.environ["BLOG_CLIENT_SECRET"].strip(),
        "refresh_token": os.environ["BLOG_REFRESH_TOKEN"].strip(), "grant_type": "refresh_token"}, timeout=30).json()
    if "access_token" not in j:
        raise RuntimeError(f"토큰 갱신 실패: {j.get('error')} / {j.get('error_description')}")
    return j["access_token"]


def check(r, what):
    """HTTP 오류면 구글이 알려 주는 이유(본문)를 함께 보여 준다."""
    if r.status_code >= 400:
        try:
            msg = r.json()["error"]
            detail = f'{msg.get("status")} / {msg.get("message")} / {[e.get("reason") for e in msg.get("errors", [])]}'
        except Exception:
            detail = r.text[:300]
        raise RuntimeError(f"{what} 실패 HTTP {r.status_code}: {detail}")


def existing_titles(blog_id, tok, limit=200):
    return existing_posts(blog_id, tok, limit)[0]


def existing_posts(blog_id, tok, limit=200):
    """(제목 목록, 라벨 목록-많이 쓴 순)"""
    from collections import Counter
    titles, labels, page = [], Counter(), None
    statuses = ["live", "draft"]
    while len(titles) < limit:
        p = {"maxResults": 50, "fields": "items(title,labels),nextPageToken", "status": statuses}
        if page:
            p["pageToken"] = page
        r = requests.get(f"{API}/{blog_id}/posts", params=p, headers={"Authorization": f"Bearer {tok}"}, timeout=30)
        if r.status_code == 403 and statuses != ["live"] and not page:
            statuses = ["live"]  # 초안 조회 권한이 없으면 공개 글만으로 중복 확인
            continue
        check(r, "글 목록 조회")
        j = r.json()
        for i in j.get("items", []):
            titles.append(i["title"]); labels.update(i.get("labels", []))
        page = j.get("nextPageToken")
        if not page:
            break
    return titles, [l for l, _ in labels.most_common()]


def sanitize(body):
    """허용한 태그 외 모든 태그 제거(스크립트·이미지 등 차단), 나머지는 텍스트로 이스케이프되지 않게 유지."""
    body = re.sub(r"<(script|style)\b.*?</\1\s*>", "", body, flags=re.S | re.I)
    out, pos = [], 0
    for m in re.finditer(r"<[^>]*>", body):
        out.append(body[pos:m.start()])
        out.append(m.group(0) if ALLOWED.fullmatch(m.group(0)) else "")
        pos = m.end()
    out.append(body[pos:])
    return "".join(out)


def is_duplicate(title, existing):
    norm = lambda t: re.sub(r"\W+", "", t).lower()
    n = norm(title)
    return any(norm(e) == n for e in existing)


def pick_labels(proposed, existing, limit=3):
    """기존 라벨 우선, 새 라벨은 최대 1개. 기존 라벨이 없으면 제안 그대로(최대 limit)."""
    if not existing:
        return list(dict.fromkeys(proposed))[:limit]
    low = {l.lower(): l for l in existing}
    keep, new = [], []
    for l in proposed:
        (keep if l.lower() in low else new).append(low.get(l.lower(), l))
    out = list(dict.fromkeys(keep))[:limit]
    if not out and new:
        out = new[:1]
    return out


def write_post(existing, ask, labels=()):
    themes = os.getenv("BLOG_THEMES", DEFAULT_THEMES)
    lang = os.getenv("BLOG_LANG") or "한국어"
    shown = "\n".join(f"- {t}" for t in existing[-60:]) or "(없음)"
    data = ask(PROMPT.format(titles=shown, themes=themes, lang=lang, labels=", ".join(labels) or "(없음)"))
    assert data.get("title") and data.get("html"), "글 생성 결과 이상"
    data["html"] = sanitize(data["html"])
    assert len(re.sub(r"<[^>]+>", "", data["html"])) >= 600, "본문이 너무 짧음"
    data["labels"] = pick_labels(data.get("labels", []), list(labels))
    return data


def publish(blog_id, tok, post, draft=False):
    body = {"kind": "blogger#post", "title": html.unescape(post["title"]), "content": post["html"],
            "labels": post.get("labels", [])[:5]}
    r = requests.post(f"{API}/{blog_id}/posts", params={"isDraft": str(draft).lower()},
                      headers={"Authorization": f"Bearer {tok}"}, json=body, timeout=60)
    check(r, "글 발행")
    return r.json().get("url", "(draft)")


def run(dry=False):
    from pipeline.script import _ask
    if dry:
        existing = ["서울 지하철 이용 가이드"]
        post = write_post(existing, _ask)
        print(post["title"], len(post["html"])); return
    blog_id = os.environ["BLOGGER_BLOG_ID"].strip()
    tok = token()
    existing, labels = existing_posts(blog_id, tok)
    for _ in range(3):  # 중복 제목이면 재작성
        post = write_post(existing, _ask, labels)
        if not is_duplicate(post["title"], existing):
            break
    else:
        raise RuntimeError("중복 제목만 생성됨")
    from pipeline import blogimage
    post["html"] = blogimage.featured(post.get("image_query") or post["title"], post["title"]) + post["html"]
    url = publish(blog_id, tok, post, draft=os.getenv("BLOG_DRAFT", "").lower() == "true")
    print("Blogger :", url)


if __name__ == "__main__":
    import sys
    run(dry="--dry" in sys.argv)
