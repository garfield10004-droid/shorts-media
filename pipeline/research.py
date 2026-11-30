"""YouTube 조회수 상위 영상 조사 (오늘 인기 / 어제 / 최근 7일)."""
import datetime as dt, json, os, pathlib, requests

API = "https://www.googleapis.com/youtube/v3"
REGION = os.getenv("TREND_REGION", "KR")


def _key():
    k = os.getenv("YOUTUBE_API_KEY")
    if not k:
        raise RuntimeError("YOUTUBE_API_KEY 가 필요합니다")
    return k


def _stats(ids):
    r = requests.get(f"{API}/videos", params={
        "part": "snippet,statistics", "id": ",".join(ids), "key": _key()}, timeout=30)
    r.raise_for_status()
    return [_row(i) for i in r.json().get("items", [])]


def _row(i):
    s, st = i["snippet"], i.get("statistics", {})
    return {"id": i["id"], "title": s["title"], "channel": s["channelTitle"],
            "tags": s.get("tags", [])[:8], "views": int(st.get("viewCount", 0)),
            "likes": int(st.get("likeCount", 0)), "published": s["publishedAt"]}


def most_popular(n=25):
    """지금 급상승 중인 인기 영상 (당일 트렌드)."""
    r = requests.get(f"{API}/videos", params={
        "part": "snippet,statistics", "chart": "mostPopular", "regionCode": REGION,
        "maxResults": n, "key": _key()}, timeout=30)
    r.raise_for_status()
    return [_row(i) for i in r.json().get("items", [])]


def top_since(days, n=25):
    """최근 N일 동안 올라온 영상 중 조회수 상위 (어제=1, 주간=7)."""
    after = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ")
    r = requests.get(f"{API}/search", params={
        "part": "id", "type": "video", "order": "viewCount", "publishedAfter": after,
        "regionCode": REGION, "maxResults": n, "key": _key()}, timeout=30)
    r.raise_for_status()
    ids = [i["id"]["videoId"] for i in r.json().get("items", [])]
    return sorted(_stats(ids), key=lambda x: -x["views"]) if ids else []


def collect():
    data = {"date": dt.date.today().isoformat(), "region": REGION,
            "today": most_popular(), "yesterday": top_since(1), "week": top_since(7)}
    p = pathlib.Path("data/trends"); p.mkdir(parents=True, exist_ok=True)
    (p / f"{data['date']}.json").write_text(json.dumps(data, ensure_ascii=False, indent=1))
    return data
