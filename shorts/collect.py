"""전날 올라온 영상 중 조회수 상위 N개 수집 (YouTube Data API v3)."""
import csv
import datetime as dt
import json
import requests
from . import config

API = "https://www.googleapis.com/youtube/v3"


def yesterday_window(today=None, tz_offset_hours=9):
    """한국시간 기준 전날 00:00~24:00 을 UTC RFC3339 로 반환."""
    today = today or (dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=tz_offset_hours)).date()
    start_local = dt.datetime.combine(today - dt.timedelta(days=1), dt.time.min)
    end_local = start_local + dt.timedelta(days=1)
    off = dt.timedelta(hours=tz_offset_hours)
    fmt = "%Y-%m-%dT%H:%M:%SZ"
    return (start_local - off).strftime(fmt), (end_local - off).strftime(fmt)


def rank_videos(items, top_n=5, by_comments=False):
    """items: [{id,title,views,likes,comments,...}] -> 조회수 순 상위, 중복 제거.
    댓글 수는 동점 처리에만 사용(영상 속 방식: 댓글 많은 영상이 전환 높음)."""
    seen, uniq = set(), []
    for it in items:
        if it["id"] not in seen:
            seen.add(it["id"])
            uniq.append(it)
    key = (lambda x: (x["comments"], x["views"])) if by_comments else (lambda x: (x["views"], x["comments"]))
    uniq.sort(key=key, reverse=True)
    return uniq[:top_n]


def _get(path, **params):
    params["key"] = config.YOUTUBE_API_KEY
    r = requests.get(f"{API}/{path}", params=params, timeout=30)
    r.raise_for_status()
    return r.json()


def fetch_top(queries, region="KR", top_n=5, today=None):
    if not config.YOUTUBE_API_KEY:
        raise RuntimeError("YOUTUBE_API_KEY 가 없습니다. (또는 --refs CSV 를 사용하세요)")
    after, before = yesterday_window(today)
    ids = []
    for q in queries:
        data = _get("search", part="id", q=q, type="video", videoDuration="short",
                    order="viewCount", publishedAfter=after, publishedBefore=before,
                    regionCode=region, maxResults=25)
        ids += [i["id"]["videoId"] for i in data.get("items", [])]
    items = []
    for i in range(0, len(ids), 50):
        data = _get("videos", part="snippet,statistics", id=",".join(ids[i:i + 50]))
        for v in data.get("items", []):
            s = v.get("statistics", {})
            items.append({
                "id": v["id"], "title": v["snippet"]["title"],
                "channel": v["snippet"]["channelTitle"],
                "description": v["snippet"].get("description", "")[:500],
                "views": int(s.get("viewCount", 0)), "likes": int(s.get("likeCount", 0)),
                "comments": int(s.get("commentCount", 0)),
                "url": f"https://youtu.be/{v['id']}",
            })
    return rank_videos(items, top_n)


def load_csv(path, top_n=5, by_comments=False):
    """수동 레퍼런스: 컬럼 id,title,views,comments,url (인스타/틱톡 등 직접 모은 것)."""
    with open(path, encoding="utf-8") as f:
        rows = [{"id": r["id"], "title": r.get("title", ""), "channel": r.get("channel", ""),
                 "description": r.get("description", ""), "views": int(r.get("views") or 0),
                 "likes": int(r.get("likes") or 0), "comments": int(r.get("comments") or 0),
                 "url": r.get("url", "")} for r in csv.DictReader(f)]
    return rank_videos(rows, top_n, by_comments)


def save(items, day):
    config.DATA.mkdir(parents=True, exist_ok=True)
    p = config.DATA / f"research_{day}.json"
    p.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")
    return p
