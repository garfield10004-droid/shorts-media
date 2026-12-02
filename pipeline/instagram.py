"""인스타그램 레퍼런스 수집 (영상 속 '어사이드' 역할).

내 PC 에서:  python -m pipeline.instagram login
            python -m pipeline.instagram collect 계정1 계정2   -> data/instagram/날짜.json (git 에 커밋하면 Actions 가 사용)

본인이 로그인한 브라우저 세션(Playwright)으로 공개 계정의 릴스를 열고, 화면이 받아오는 JSON 응답에서
조회수/좋아요/댓글수를 읽는다. 영상 속 기준대로 계정별 '댓글 많은 순'으로 정렬해 CSV 로 저장한다.

주의: 약관상 자동 수집은 계정 제한 위험이 있다. 내 PC 에서, 느리게(기본 3~6초 간격), 소량만 돌릴 것.
인스타는 서버/클라우드 IP 를 막으므로 로컬 PC 에서 실행해야 한다. 우회/스텔스 기능은 넣지 않았다.
"""
import csv
import json
import random
import re
import time
from pathlib import Path
import sys

DATA = Path("data")

SESSION = lambda: DATA / "ig_session.json"  # 로그인 세션: 개인 정보이므로 .gitignore 처리


def extract_posts(obj, found=None):
    """응답 JSON 어디에 있든 code + comment_count 를 가진 노드를 찾아 평탄화."""
    found = {} if found is None else found
    if isinstance(obj, dict):
        code = obj.get("code")
        if code and ("comment_count" in obj or "like_count" in obj or "play_count" in obj):
            cap = obj.get("caption")
            text = cap.get("text", "") if isinstance(cap, dict) else (cap or "")
            user = (obj.get("user") or obj.get("owner") or {}).get("username", "")
            prev = found.get(code, {})
            found[code] = {
                "id": code, "channel": user or prev.get("channel", ""),
                "title": (text or prev.get("title", "")).split("\n")[0][:80],
                "description": (text or prev.get("description", ""))[:500],
                "views": obj.get("play_count") or obj.get("view_count") or prev.get("views", 0) or 0,
                "likes": max(obj.get("like_count") or 0, prev.get("likes", 0)),
                "comments": max(obj.get("comment_count") or 0, prev.get("comments", 0)),
                "url": f"https://www.instagram.com/reel/{code}/",
            }
        for v in obj.values():
            extract_posts(v, found)
    elif isinstance(obj, list):
        for v in obj:
            extract_posts(v, found)
    return found


def top_by_comments(posts, per_account=3):
    """계정별로 댓글 많은 순 상위 N개 (영상: 댓글 적은 건 카피하지 않는다)."""
    by = {}
    for p in posts:
        by.setdefault(p["channel"], []).append(p)
    out = []
    for lst in by.values():
        out += sorted(lst, key=lambda x: (x["comments"], x["views"]), reverse=True)[:per_account]
    return sorted(out, key=lambda x: x["comments"], reverse=True)


def login():
    """창이 열리면 직접 로그인 -> 터미널에서 Enter. 세션을 data/ig_session.json 에 저장."""
    from playwright.sync_api import sync_playwright
    DATA.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as pw:
        b = pw.chromium.launch(headless=False)
        ctx = b.new_context()
        ctx.new_page().goto("https://www.instagram.com/accounts/login/")
        input("인스타그램에 로그인한 뒤 Enter 를 누르세요...")
        ctx.storage_state(path=str(SESSION()))
        b.close()
    print("세션 저장:", SESSION())


def collect(accounts, per_account=3, max_scroll=4, headless=True):
    from playwright.sync_api import sync_playwright
    if not SESSION().exists():
        raise RuntimeError("먼저 `python -m shorts ig-login` 으로 로그인하세요")
    posts = {}
    with sync_playwright() as pw:
        b = pw.chromium.launch(headless=headless)
        ctx = b.new_context(storage_state=str(SESSION()), locale="ko-KR")
        page = ctx.new_page()

        def on_response(resp):
            if "instagram.com" in resp.url and "json" in (resp.headers.get("content-type") or ""):
                try:
                    extract_posts(json.loads(resp.text()), posts)
                except Exception:
                    pass
        page.on("response", on_response)
        for acc in accounts:
            acc = acc.strip().lstrip("@")
            page.goto(f"https://www.instagram.com/{acc}/reels/", wait_until="domcontentloaded")
            for _ in range(max_scroll):
                time.sleep(random.uniform(3, 6))
                page.mouse.wheel(0, 2500)
            for a in page.locator("a[href*='/reel/']").all()[: per_account * 3]:  # 응답에 없는 건 링크로 보강
                m = re.search(r"/reel/([^/]+)/", a.get_attribute("href") or "")
                if m:
                    posts.setdefault(m.group(1), {"id": m.group(1), "channel": acc, "title": "", "description": "",
                                                  "views": 0, "likes": 0, "comments": 0,
                                                  "url": f"https://www.instagram.com/reel/{m.group(1)}/"})
        b.close()
    return top_by_comments(list(posts.values()), per_account)


def save_csv(items, path):
    cols = ["id", "title", "channel", "description", "views", "likes", "comments", "url"]
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, cols)
        w.writeheader()
        w.writerows({c: i.get(c, "") for c in cols} for i in items)
    return path


def load_latest(max_age_days=3):
    """최근 수집본(data/instagram/*.json)을 읽어 반환. 없으면 []."""
    import datetime as dt
    d = DATA / "instagram"
    if not d.exists():
        return []
    for f in sorted(d.glob("*.json"), reverse=True):
        try:
            age = (dt.date.today() - dt.date.fromisoformat(f.stem)).days
        except ValueError:
            continue
        if age <= max_age_days:
            return json.loads(f.read_text(encoding="utf-8"))
    return []


def save_json(items):
    import datetime as dt
    d = DATA / "instagram"
    d.mkdir(parents=True, exist_ok=True)
    p = d / f"{dt.date.today().isoformat()}.json"
    p.write_text(json.dumps(items, ensure_ascii=False, indent=1), encoding="utf-8")
    return p


if __name__ == "__main__":
    cmd, rest = (sys.argv[1] if len(sys.argv) > 1 else ""), sys.argv[2:]
    if cmd == "login":
        login()
    elif cmd == "collect" and rest:
        items = collect(rest)
        print(f"{len(items)}개 수집 ->", save_json(items))
    else:
        print("사용법: python -m pipeline.instagram login | collect 계정1 계정2 ...")
