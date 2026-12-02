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


def instagram(video_url, caption):
    uid, tok = os.getenv("IG_USER_ID"), os.getenv("IG_ACCESS_TOKEN")
    if not (uid and tok):
        return "skip(no creds)"
    g = "https://graph.facebook.com/v21.0"
    c = requests.post(f"{g}/{uid}/media", data={"media_type": "REELS", "video_url": video_url,
                                               "caption": caption, "access_token": tok}, timeout=60).json()
    cid = c["id"]
    for _ in range(40):  # 인스타가 영상을 처리할 때까지 대기
        s = requests.get(f"{g}/{cid}", params={"fields": "status_code", "access_token": tok}, timeout=30).json()
        if s.get("status_code") == "FINISHED":
            break
        time.sleep(6)
    p = requests.post(f"{g}/{uid}/media_publish", data={"creation_id": cid, "access_token": tok}, timeout=60).json()
    return "instagram media_id=" + str(p.get("id"))
