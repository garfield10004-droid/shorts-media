"""토큰 점검: 영상·글을 만들지 않고 YT_* / BLOG_* / TIKTOK / 인스타 토큰과 Claude API 크레딧이 살아 있는지 확인.
결과는 data/token_status.json 에 남긴다(채팅 알림 루틴이 읽음). 비밀값은 출력하지 않는다(클라이언트 ID는 끝 6자리만)."""
import datetime as dt, json, os, sys
import requests

STATUS_PATH = "data/token_status.json"
REMIND_EVERY_DAYS = 3  # 같은 문제는 처음 생긴 날과 그 뒤 3일마다 다시 알림
KST = dt.timezone(dt.timedelta(hours=9))

NEED = {"YT": "youtube.upload", "BLOG": "blogger"}


def check(prefix):
    cid, sec, rt = (os.getenv(f"{prefix}_CLIENT_ID", "").strip(), os.getenv(f"{prefix}_CLIENT_SECRET", "").strip(),
                    os.getenv(f"{prefix}_REFRESH_TOKEN", "").strip())
    if not (cid and sec and rt):
        return f"{prefix}: 시크릿 없음", False
    j = requests.post("https://oauth2.googleapis.com/token", data={
        "client_id": cid, "client_secret": sec, "refresh_token": rt, "grant_type": "refresh_token"}, timeout=30).json()
    tail = f"(클라이언트 …{cid.split('.')[0][-6:]})"
    if "access_token" not in j:
        return f"{prefix}: ❌ 토큰 갱신 실패 {tail}: {j.get('error')} / {j.get('error_description')}", False
    info = requests.get("https://oauth2.googleapis.com/tokeninfo", params={"access_token": j["access_token"]}, timeout=30).json()
    scopes = [s.rsplit("/", 1)[-1] for s in info.get("scope", "").split()]
    ok = NEED[prefix] in scopes
    mark = "✅" if ok else "❌ 필요한 권한 없음"
    return f"{prefix}: {mark} {tail} 권한={', '.join(scopes) or '(없음)'}", ok


def check_tiktok():
    ck, cs, rt = (os.getenv(f"TIKTOK_{k}", "").strip() for k in ("CLIENT_KEY", "CLIENT_SECRET", "REFRESH_TOKEN"))
    if not (ck and cs and rt):
        return "TIKTOK: 시크릿 없음(건너뜀)", True  # 선택 기능이라 실패로 치지 않음
    j = requests.post("https://open.tiktokapis.com/v2/oauth/token/", data={
        "client_key": ck, "client_secret": cs, "grant_type": "refresh_token", "refresh_token": rt},
        headers={"Content-Type": "application/x-www-form-urlencoded"}, timeout=30).json()
    if "access_token" not in j:
        return f"TIKTOK: ❌ 토큰 갱신 실패: {j.get('error')} / {j.get('error_description')}", False
    ok = "video.publish" in (j.get("scope") or "") or "video.upload" in (j.get("scope") or "")
    return f"TIKTOK: {'✅' if ok else '❌ 업로드 권한 없음'} 권한={j.get('scope')}", ok


def fb_token_days(tok):
    """페이스북 방식 토큰의 남은 날(만료 없음이면 None, 못 읽으면 -1)."""
    try:
        d = requests.get("https://graph.facebook.com/debug_token",
                         params={"input_token": tok, "access_token": tok}, timeout=30).json().get("data") or {}
    except requests.RequestException:
        return -1
    exp = int(d.get("expires_at") or 0)
    if not d or not d.get("is_valid", True):
        return -1
    if exp == 0:
        return None
    return int((exp - dt.datetime.now(dt.timezone.utc).timestamp()) // 86400)


def check_claude(models=("claude-haiku-5-5", "claude-sonnet-5-5")):
    """아주 작은 호출 한 번으로 키와 크레딧이 살아 있는지 본다(잔액 자체를 읽는 API는 없음)."""
    key = os.getenv("ANTHROPIC_API_KEY", "").strip()
    if not key:
        return "CLAUDE: ❌ 시크릿 없음 (ANTHROPIC_API_KEY)", False
    import anthropic
    client = anthropic.Anthropic(api_key=key, max_retries=1)
    for m in models:
        try:
            client.messages.create(model=m, max_tokens=16, messages=[{"role": "user", "content": "ok"}])
            return f"CLAUDE: ✅ 크레딧 있음 (시험 모델 {m})", True
        except anthropic.NotFoundError:
            continue  # 이 모델을 못 쓰는 계정이면 다음 모델로
        except anthropic.APIStatusError as e:
            msg = str(getattr(e, "message", e))
            if "credit balance" in msg.lower():
                return "CLAUDE: ❌ 크레딧 부족 (콘솔 Plans & Billing 에서 충전해야 자동 제작이 다시 돌아감)", False
            if e.status_code in (401, 403):
                return f"CLAUDE: ❌ API 키가 거부됨 ({e.status_code})", False
            return f"CLAUDE: ❌ API 오류 {e.status_code}", False
        except anthropic.APIConnectionError:
            return "CLAUDE: ❌ API 연결 실패(일시적일 수 있음)", False
    return "CLAUDE: ❌ 시험할 모델을 찾지 못함", False


def check_instagram(warn_days=10):
    """IG 토큰 점검. Instagram 로그인 방식은 60일짜리라 여기서 매일 연장(refresh)하고 남은 날을 본다."""
    from pipeline import upload
    tok = os.getenv("IG_ACCESS_TOKEN", "").strip()
    if not tok:
        return "INSTAGRAM: 시크릿 없음(건너뜀)", True
    try:
        host, uid, name, kind = upload.ig_account(tok)
    except Exception as e:
        days = fb_token_days(tok)
        left = "" if days == -1 else (" 토큰 만료 없음" if days is None else f" 토큰 남은 기간≈{days}일")
        return f"INSTAGRAM: ❌ {e}{left}", False
    head = f"INSTAGRAM: @{name} (id …{uid[-4:]}, {kind} 방식)"
    if kind != "instagram":
        days = fb_token_days(tok)
        if days == -1:
            return f"{head} ✅ (만료일은 못 읽음)", True
        if days is None:
            return f"{head} ✅ 토큰 만료 없음", True
        return f"{head} {'✅' if days > warn_days else '❌ 곧 만료'} 남은 기간≈{days}일", days > warn_days
    r = requests.get("https://graph.instagram.com/refresh_access_token",
                     params={"grant_type": "ig_refresh_token", "access_token": tok}, timeout=30).json()
    if "error" in r:  # 발급 24시간 이내 토큰은 연장이 안 됨 → 사용은 가능하므로 통과
        return f"{head} ✅ (연장 보류: {r['error'].get('message')})", True
    days = int(r.get("expires_in", 0)) // 86400
    note = "" if r.get("access_token") in (None, tok) else " (새 토큰이 발급됨: 만료 전에 시크릿 교체 필요)"
    ok = days > warn_days
    return f"{head} {'✅' if ok else f'❌ 곧 만료'} 남은 기간≈{days}일{note}", ok


def _name(line):
    return line.split(":", 1)[0].strip()


def build_status(results, prev=None, now=None):
    """점검 결과 + 어제 상태 → 오늘 상태. 새 문제이거나 같은 문제가 REMIND_EVERY_DAYS 일마다 alert=True."""
    now = now or dt.datetime.now(dt.timezone.utc)
    today = now.astimezone(KST).date()
    before = {p["name"]: p for p in (prev or {}).get("problems", [])}
    items, problems, alerts = [], [], []
    for line, ok in results:
        name = _name(line)
        items.append({"name": name, "ok": ok, "msg": line})
        if ok:
            continue
        first = before.get(name, {}).get("first_seen") or today.isoformat()
        days = (today - dt.date.fromisoformat(first)).days
        problems.append({"name": name, "msg": line, "first_seen": first, "days": days})
        if days % REMIND_EVERY_DAYS == 0:
            alerts.append(f"{name}: {'새 문제' if days == 0 else f'{days}일째 계속'}")
    resolved = [n for n in before if n not in {p["name"] for p in problems}]
    return {"checked_at": now.isoformat(timespec="seconds"), "checked_kst": now.astimezone(KST).strftime("%Y-%m-%d %H:%M"),
            "alert": bool(alerts), "alert_reason": alerts, "problems": problems, "resolved_today": resolved,
            "items": items}


def run_all():
    return [check(p) for p in ("YT", "BLOG")] + [check_tiktok(), check_instagram(), check_claude()]


if __name__ == "__main__":
    results = run_all()
    for line, _ in results:
        print(line)
    same = os.getenv("YT_CLIENT_ID", "").strip() == os.getenv("BLOG_CLIENT_ID", "").strip()
    print("YT와 BLOG 클라이언트 ID 동일:", "예" if same else "아니오")
    try:
        prev = json.load(open(STATUS_PATH, encoding="utf-8"))
    except (OSError, ValueError):
        prev = None
    status = build_status(results, prev)
    os.makedirs(os.path.dirname(STATUS_PATH), exist_ok=True)
    with open(STATUS_PATH, "w", encoding="utf-8") as f:
        json.dump(status, f, ensure_ascii=False, indent=1)
    print("알림 필요:", status["alert_reason"] or "없음")
    if "--strict" in sys.argv and status["problems"]:
        print("::error::점검 실패 항목이 있습니다. 위 ❌ 줄을 확인하세요.")
        sys.exit(1)
