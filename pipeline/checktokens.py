"""토큰 점검: 영상·글을 만들지 않고 YT_* / BLOG_* 토큰이 살아 있는지, 어떤 권한이 있는지만 확인.
비밀값은 출력하지 않는다(클라이언트 ID는 끝 6자리만)."""
import os, sys
import requests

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


def check_instagram(warn_days=10):
    """IG 토큰 점검. Instagram 로그인 방식(IGAA…)은 60일짜리라 여기서 매일 연장(refresh)하고 남은 날을 본다."""
    tok = os.getenv("IG_ACCESS_TOKEN", "").strip()
    if not tok:
        return "INSTAGRAM: 시크릿 없음(건너뜀)", True
    if tok.startswith("IG"):
        me = requests.get("https://graph.instagram.com/v21.0/me",
                          params={"fields": "user_id,username,account_type", "access_token": tok}, timeout=30).json()
        if "error" in me:
            return f"INSTAGRAM: ❌ 토큰 오류: {me['error'].get('message')}", False
        r = requests.get("https://graph.instagram.com/refresh_access_token",
                         params={"grant_type": "ig_refresh_token", "access_token": tok}, timeout=30).json()
        if "error" in r:  # 발급 24시간 이내 토큰은 연장이 안 됨 → 사용은 가능하므로 통과
            return f"INSTAGRAM: ✅ @{me.get('username')} (연장 보류: {r['error'].get('message')})", True
        days = int(r.get("expires_in", 0)) // 86400
        same = r.get("access_token") == tok
        ok = days > warn_days and (same or days > 0)
        note = "" if same or "access_token" not in r else " (새 토큰이 발급됨: 만료 전에 시크릿 교체 필요)"
        mark = "✅" if ok else f"❌ 곧 만료({days}일)"
        return f"INSTAGRAM: {mark} @{me.get('username')} {me.get('account_type')} 남은 기간≈{days}일{note}", ok
    uid = os.getenv("IG_USER_ID", "").strip()
    if not uid:
        return "INSTAGRAM: ❌ 페이스북 방식 토큰은 IG_USER_ID 시크릿도 필요", False
    me = requests.get(f"https://graph.facebook.com/v21.0/{uid}",
                      params={"fields": "username", "access_token": tok}, timeout=30).json()
    if "error" in me:
        return f"INSTAGRAM: ❌ 토큰 오류: {me['error'].get('message')}", False
    return f"INSTAGRAM: ✅ @{me.get('username')} (페이스북 페이지 방식)", True


if __name__ == "__main__":
    results = [check(p) for p in ("YT", "BLOG")] + [check_tiktok(), check_instagram()]
    for line, _ in results:
        print(line)
    same = os.getenv("YT_CLIENT_ID", "").strip() == os.getenv("BLOG_CLIENT_ID", "").strip()
    print("YT와 BLOG 클라이언트 ID 동일:", "예" if same else "아니오")
    if not all(ok for _, ok in results):
        print("::error::점검 실패 항목이 있습니다. 위 ❌ 줄을 확인하세요.")
        sys.exit(1)
