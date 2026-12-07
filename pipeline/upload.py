"""YouTube / TikTok / Instagram 자동 업로드. 환경변수(시크릿)가 있는 플랫폼만 실행."""
import os, time, pathlib, requests


def youtube(path, title, desc, tags):
    need = ("YT_CLIENT_ID", "YT_CLIENT_SECRET", "YT_REFRESH_TOKEN")
    if not all(os.getenv(k) for k in need):
        return "skip(no creds)"
    j = requests.post("https://oauth2.googleapis.com/token", data={
        "client_id": os.environ["YT_CLIENT_ID"].strip(), "client_secret": os.environ["YT_CLIENT_SECRET"].strip(),
        "refresh_token": os.environ["YT_REFRESH_TOKEN"].strip(), "grant_type": "refresh_token"},
        timeout=30).json()
    if "access_token" not in j:
        raise RuntimeError(f"토큰 갱신 실패: {j.get('error')} / {j.get('error_description')}")
    tok = j["access_token"]
    meta = {"snippet": {"title": (title + " #Shorts")[:100], "description": desc,
                        "tags": tags[:15], "categoryId": "22"},
            "status": {"privacyStatus": os.getenv("YT_PRIVACY") or "public",
                       "selfDeclaredMadeForKids": False}}
    h = {"Authorization": f"Bearer {tok}", "Content-Type": "application/json"}
    r = requests.post("https://www.googleapis.com/upload/youtube/v3/videos"
                      "?uploadType=resumable&part=snippet,status", json=meta, headers=h, timeout=60)
    if not r.ok:
        raise RuntimeError(f"업로드 시작 실패 {r.status_code}: {r.text[:400]}")
    up = requests.put(r.headers["Location"], data=pathlib.Path(path).read_bytes(),
                      headers={"Content-Type": "video/mp4"}, timeout=600)
    up.raise_for_status()
    return "https://youtube.com/shorts/" + up.json()["id"]


TT_API = "https://open.tiktokapis.com"


def tiktok_token():
    """액세스 토큰(24시간 수명)을 refresh token 으로 매번 새로 받는다. 없으면 None.
    TIKTOK_ACCESS_TOKEN 만 있으면 그걸 그대로 쓴다(수동·임시용)."""
    ck, cs, rt = (os.getenv(k, "").strip() for k in ("TIKTOK_CLIENT_KEY", "TIKTOK_CLIENT_SECRET", "TIKTOK_REFRESH_TOKEN"))
    if ck and cs and rt:
        j = requests.post(f"{TT_API}/v2/oauth/token/", data={
            "client_key": ck, "client_secret": cs, "grant_type": "refresh_token", "refresh_token": rt},
            headers={"Content-Type": "application/x-www-form-urlencoded"}, timeout=30).json()
        if "access_token" not in j:
            raise RuntimeError(f"틱톡 토큰 갱신 실패: {j.get('error')} / {j.get('error_description')}")
        return j["access_token"]
    return os.getenv("TIKTOK_ACCESS_TOKEN", "").strip() or None


def tiktok(path, caption):
    tok = tiktok_token()
    if not tok:
        return "skip(no creds)"
    data = pathlib.Path(path).read_bytes()
    h = {"Authorization": f"Bearer {tok}", "Content-Type": "application/json; charset=UTF-8"}
    init = requests.post(f"{TT_API}/v2/post/publish/video/init/", headers=h, json={
        "post_info": {"title": caption[:2200],
                      "privacy_level": os.getenv("TIKTOK_PRIVACY") or "SELF_ONLY"},  # 앱 심사 통과 후 PUBLIC_TO_EVERYONE
        "source_info": {"source": "FILE_UPLOAD", "video_size": len(data),
                        "chunk_size": len(data), "total_chunk_count": 1}}, timeout=60).json()
    if (init.get("error") or {}).get("code", "ok") != "ok":
        raise RuntimeError(f"틱톡 업로드 시작 실패: {init['error'].get('code')} / {init['error'].get('message')}")
    requests.put(init["data"]["upload_url"], data=data, headers={
        "Content-Type": "video/mp4",
        "Content-Range": f"bytes 0-{len(data)-1}/{len(data)}"}, timeout=600).raise_for_status()
    return "tiktok publish_id=" + init["data"]["publish_id"]


IG_HOST = "https://graph.instagram.com/v21.0"   # 'Instagram 로그인' 방식 토큰(IGAA…)
FB_HOST = "https://graph.facebook.com/v21.0"    # 페이스북 방식 토큰(EAA…)


def _ig_check(j, what):
    if "error" in j:
        e = j["error"]
        raise RuntimeError(f"인스타 {what} 실패: {e.get('code')}/{e.get('error_subcode')} {e.get('message')}")
    return j


def ig_account(tok):
    """토큰 형식을 가리지 않고 (API 주소, 인스타 계정 ID, 사용자명, 방식)을 알아낸다.
    ① graph.instagram.com/me 로 시도 ② 안 되면 페이스북 방식: IG_USER_ID 또는 연결된 페이지의 인스타 계정."""
    uid = (os.getenv("IG_USER_ID") or "").strip()
    me = requests.get(f"{IG_HOST}/me", params={"fields": "user_id,username", "access_token": tok}, timeout=30).json()
    if "error" not in me:
        return IG_HOST, uid or str(me.get("user_id") or me["id"]), me.get("username"), "instagram"
    if uid:
        j = _ig_check(requests.get(f"{FB_HOST}/{uid}", params={"fields": "username", "access_token": tok},
                                   timeout=30).json(), "계정 조회")
        return FB_HOST, uid, j.get("username"), "facebook"
    j = requests.get(f"{FB_HOST}/me/accounts", params={
        "fields": "name,instagram_business_account{id,username}", "access_token": tok}, timeout=30).json()
    if "error" in j:
        raise RuntimeError(f"인스타 토큰 확인 실패: 인스타 방식 오류={me['error'].get('message')} / "
                           f"페이스북 방식 오류={j['error'].get('message')}")
    for pg in j.get("data", []):
        ig = pg.get("instagram_business_account")
        if ig:
            return FB_HOST, str(ig["id"]), ig.get("username"), "facebook"
    perms = requests.get(f"{FB_HOST}/me/permissions", params={"access_token": tok}, timeout=30).json().get("data", [])
    granted = ",".join(x["permission"] for x in perms if x.get("status") == "granted") or "(알 수 없음)"
    raise RuntimeError(f"토큰은 유효하지만 연결된 인스타 프로페셔널 계정을 찾지 못했습니다 "
                       f"(페이스북 방식, 보이는 페이지 {len(j.get('data', []))}개, 권한={granted})")


def wait_public(url, tries=40, gap=10):
    """GitHub Pages 에 영상이 올라올 때까지 대기(최대 약 7분). 준비되면 True."""
    for _ in range(tries):
        try:
            if requests.head(url, timeout=20, allow_redirects=True).status_code == 200:
                return True
        except requests.RequestException:
            pass
        time.sleep(gap)
    return False


def instagram(video_url, caption, poll=6):
    tok = (os.getenv("IG_ACCESS_TOKEN") or "").strip()
    if not tok:
        return "skip(no creds)"
    g, uid, _, _ = ig_account(tok)
    c = _ig_check(requests.post(f"{g}/{uid}/media", data={
        "media_type": "REELS", "video_url": video_url, "caption": caption[:2200], "share_to_feed": "true",
        "access_token": tok}, timeout=60).json(), "컨테이너 생성")
    cid, st = c["id"], {}
    for _ in range(60):  # 인스타가 영상을 내려받아 처리할 때까지 대기(최대 약 6분)
        st = requests.get(f"{g}/{cid}", params={"fields": "status_code,status", "access_token": tok}, timeout=30).json()
        if st.get("status_code") in ("FINISHED", "ERROR", "EXPIRED"):
            break
        time.sleep(poll)
    if st.get("status_code") != "FINISHED":
        raise RuntimeError(f"인스타 영상 처리 실패: {st.get('status_code')} {st.get('status') or ''} ({video_url})")
    p = _ig_check(requests.post(f"{g}/{uid}/media_publish", data={"creation_id": cid, "access_token": tok},
                                timeout=60).json(), "게시")
    return "instagram media_id=" + str(p["id"])
