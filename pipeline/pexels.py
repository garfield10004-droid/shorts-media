"""Pexels 무료 세로 스톡 영상 검색·다운로드 (상업 사용 가능, 출처 표기 불필요). 키/결과 없으면 None."""
import os, pathlib, random, requests

API = "https://api.pexels.com/videos/search"


def _pexels(query, dest, used):
    key = os.getenv("PEXELS_API_KEY", "").strip()
    if not key or not query:
        return None
    try:
        r = requests.get(API, headers={"Authorization": key}, timeout=30, params={
            "query": query, "orientation": "portrait", "size": "medium", "per_page": 15})
        r.raise_for_status()
        cands = []
        for v in r.json().get("videos", []):
            if v["id"] in used or v.get("duration", 0) < 3:
                continue
            files = [f for f in v.get("video_files", []) if f.get("file_type") == "video/mp4"
                     and f.get("height", 0) >= 1280 and f.get("width", 0) >= 720]
            if files:  # 충분한 해상도 중 가장 작은 파일(다운로드 빠름)
                cands.append((v["id"], min(files, key=lambda f: f["height"])["link"]))
        if not cands:
            return None
        vid, link = random.choice(cands[:6])
        used.add(vid)
        pathlib.Path(dest).write_bytes(requests.get(link, timeout=120).content)
        return pathlib.Path(dest)
    except Exception as e:  # 스톡 실패는 그라데이션 카드로 대체
        print(f"pexels 실패({query}): {e}")
        return None


def _pixabay(query, dest, used):
    key = os.getenv("PIXABAY_API_KEY", "").strip()
    if not key or not query:
        return None
    try:
        r = requests.get("https://pixabay.com/api/videos/", timeout=30, params={
            "key": key, "q": query, "per_page": 20, "safesearch": "true"})
        if not r.ok:
            raise RuntimeError(f"HTTP {r.status_code} {r.text[:200]!r}")
        vert, wide = [], []
        for h in r.json().get("hits", []):
            if h["id"] in used or h.get("duration", 0) < 3:
                continue
            for size in ("large", "medium"):  # 해상도 높은 것 우선, 없으면 medium
                v = h.get("videos", {}).get(size) or {}
                if v.get("url") and v.get("height", 0) >= 720:
                    (vert if v["height"] > v["width"] else wide).append((h["id"], v["url"]))
                    break
        pool = vert or wide  # 세로 영상 우선, 없으면 가로를 가운데 크롭
        if not pool:
            return None
        vid, link = random.choice(pool[:6])
        used.add(vid)
        pathlib.Path(dest).write_bytes(requests.get(link, timeout=120).content)
        return pathlib.Path(dest)
    except Exception as e:
        import re
        raw = os.getenv("PIXABAY_API_KEY", "")
        print(f"pixabay 실패({query}): {e} | 키 길이={len(raw)} 공백/줄바꿈포함={raw != raw.strip()} "
              f"패턴={re.sub(r'[a-z]', 'a', re.sub(r'[A-Z]', 'A', re.sub(r'[0-9]', '9', raw.strip())))} 형식(숫자-영숫자)={bool(re.fullmatch(r'\\d+-[0-9a-f]+', raw.strip()))}")
        return None


def fetch(query, dest, used=None):
    """Pexels → Pixabay 순서로 시도. 키가 없거나 결과가 없으면 None(그라데이션 카드로 대체)."""
    used = used if used is not None else set()
    return _pexels(query, dest, used) or _pixabay(query, dest, used)
