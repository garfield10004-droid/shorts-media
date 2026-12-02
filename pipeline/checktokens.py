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


if __name__ == "__main__":
    results = [check(p) for p in ("YT", "BLOG")]
    for line, _ in results:
        print(line)
    same = os.getenv("YT_CLIENT_ID", "").strip() == os.getenv("BLOG_CLIENT_ID", "").strip()
    print("YT와 BLOG 클라이언트 ID 동일:", "예" if same else "아니오")
    if not all(ok for _, ok in results):
        print("::error::점검 실패 항목이 있습니다. 위 ❌ 줄을 확인하세요.")
        sys.exit(1)
