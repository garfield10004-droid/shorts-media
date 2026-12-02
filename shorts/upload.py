"""업로드 자동화: YouTube Shorts / Instagram Reels / TikTok (각 공식 API).

환경변수
  YouTube : YT_CLIENT_ID, YT_CLIENT_SECRET, YT_REFRESH_TOKEN   (python -m shorts yt-auth 로 발급)
  Instagram: IG_USER_ID, IG_ACCESS_TOKEN                        (비즈니스/크리에이터 계정 + Graph API)
  TikTok  : TIKTOK_ACCESS_TOKEN                                 (Content Posting API, scope video.publish)
"""
import os
import time
from pathlib import Path
import requests

GRAPH = "https://graph.facebook.com/v21.0"
RUPLOAD = "https://rupload.facebook.com/ig-api-upload/v21.0"
TIKTOK = "https://open.tiktokapis.com/v2/post/publish"
CHUNK = 10 * 1024 * 1024


def build_text(meta, limit=None):
    """제목+설명+해시태그. 광고 표기가 빠지지 않게 보장."""
    body = meta["description"].strip()
    if meta.get("disclosure") and meta["disclosure"] not in body:
        body += f"\n{meta['disclosure']}"
    tags = " ".join(meta.get("tags", []))
    text = f"{meta['title']}\n{body}\n{tags}".strip()
    return text[:limit] if limit else text


def yt_snippet(meta):
    tags = [t.lstrip("#") for t in meta.get("tags", [])]
    title = meta["title"]
    if "#shorts" not in title.lower():
        title = f"{title[:90]} #Shorts"
    return {"snippet": {"title": title[:100], "description": build_text(meta, 4900),
                        "tags": tags[:15], "categoryId": "22"},
            "status": {"privacyStatus": os.environ.get("YT_PRIVACY", "public"),
                       "selfDeclaredMadeForKids": False}}


def youtube(video, meta):
    r = requests.post("https://oauth2.googleapis.com/token", timeout=30, data={
        "client_id": os.environ["YT_CLIENT_ID"], "client_secret": os.environ["YT_CLIENT_SECRET"],
        "refresh_token": os.environ["YT_REFRESH_TOKEN"], "grant_type": "refresh_token"})
    r.raise_for_status()
    auth = {"Authorization": f"Bearer {r.json()['access_token']}"}
    size = Path(video).stat().st_size
    init = requests.post("https://www.googleapis.com/upload/youtube/v3/videos"
                         "?uploadType=resumable&part=snippet,status", json=yt_snippet(meta), timeout=30,
                         headers={**auth, "X-Upload-Content-Type": "video/mp4",
                                  "X-Upload-Content-Length": str(size)})
    init.raise_for_status()
    with open(video, "rb") as f:
        up = requests.put(init.headers["Location"], data=f, headers={**auth, "Content-Type": "video/mp4"},
                          timeout=600)
    up.raise_for_status()
    vid = up.json()["id"]
    return {"platform": "youtube", "id": vid, "url": f"https://youtube.com/shorts/{vid}"}


def instagram(video, meta):
    uid, tok = os.environ["IG_USER_ID"], os.environ["IG_ACCESS_TOKEN"]
    c = requests.post(f"{GRAPH}/{uid}/media", timeout=60, data={
        "media_type": "REELS", "upload_type": "resumable",
        "caption": build_text(meta, 2200), "access_token": tok})
    c.raise_for_status()
    cid = c.json()["id"]
    size = Path(video).stat().st_size
    with open(video, "rb") as f:
        u = requests.post(f"{RUPLOAD}/{cid}", data=f, timeout=600, headers={
            "Authorization": f"OAuth {tok}", "offset": "0", "file_size": str(size)})
    u.raise_for_status()
    for _ in range(60):  # 처리 완료 대기 (최대 ~5분)
        st = requests.get(f"{GRAPH}/{cid}", params={"fields": "status_code", "access_token": tok}, timeout=30).json()
        if st.get("status_code") == "FINISHED":
            break
        if st.get("status_code") == "ERROR":
            raise RuntimeError(f"Instagram 처리 실패: {st}")
        time.sleep(5)
    else:
        raise RuntimeError("Instagram 처리 시간 초과")
    p = requests.post(f"{GRAPH}/{uid}/media_publish", data={"creation_id": cid, "access_token": tok}, timeout=60)
    p.raise_for_status()
    return {"platform": "instagram", "id": p.json()["id"]}


def tiktok_init_body(meta, size):
    chunk = min(size, CHUNK)
    return {"post_info": {"title": build_text(meta, 2200),
                          "privacy_level": os.environ.get("TIKTOK_PRIVACY", "SELF_ONLY")},
            "source_info": {"source": "FILE_UPLOAD", "video_size": size, "chunk_size": chunk,
                            "total_chunk_count": -(-size // chunk)}}


def tiktok(video, meta):
    auth = {"Authorization": f"Bearer {os.environ['TIKTOK_ACCESS_TOKEN']}"}
    size = Path(video).stat().st_size
    body = tiktok_init_body(meta, size)
    r = requests.post(f"{TIKTOK}/video/init/", json=body, headers=auth, timeout=60)
    r.raise_for_status()
    data = r.json()["data"]
    chunk = body["source_info"]["chunk_size"]
    with open(video, "rb") as f:
        for start in range(0, size, chunk):
            part = f.read(chunk)
            end = start + len(part) - 1
            requests.put(data["upload_url"], data=part, timeout=600, headers={
                "Content-Type": "video/mp4", "Content-Length": str(len(part)),
                "Content-Range": f"bytes {start}-{end}/{size}"}).raise_for_status()
    return {"platform": "tiktok", "id": data["publish_id"]}


UPLOADERS = {"youtube": youtube, "instagram": instagram, "tiktok": tiktok}


def upload_all(video, meta, platforms):
    """한 곳이 실패해도 나머지는 계속. 결과 리스트 반환."""
    results = []
    for p in platforms:
        try:
            results.append(UPLOADERS[p](video, meta))
        except Exception as e:  # noqa: BLE001
            results.append({"platform": p, "error": str(e)})
    return results


def yt_auth():
    """한 번만: 브라우저 승인 -> refresh token 출력. (구글 클라우드에서 'Desktop' OAuth 클라이언트 필요)"""
    import http.server
    import urllib.parse
    import webbrowser
    cid, sec = os.environ["YT_CLIENT_ID"], os.environ["YT_CLIENT_SECRET"]
    redirect = "http://localhost:8765"
    url = "https://accounts.google.com/o/oauth2/v2/auth?" + urllib.parse.urlencode({
        "client_id": cid, "redirect_uri": redirect, "response_type": "code", "access_type": "offline",
        "prompt": "consent", "scope": "https://www.googleapis.com/auth/youtube.upload"})
    got = {}

    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            got["code"] = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query).get("code", [""])[0]
            self.send_response(200)
            self.end_headers()
            self.wfile.write("완료. 창을 닫아도 됩니다.".encode())

        def log_message(self, *a):
            pass
    webbrowser.open(url)
    print("브라우저에서 승인하세요:", url)
    http.server.HTTPServer(("localhost", 8765), H).handle_request()
    r = requests.post("https://oauth2.googleapis.com/token", timeout=30, data={
        "code": got["code"], "client_id": cid, "client_secret": sec,
        "redirect_uri": redirect, "grant_type": "authorization_code"})
    r.raise_for_status()
    print("YT_REFRESH_TOKEN =", r.json()["refresh_token"])
