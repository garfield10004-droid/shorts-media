"""Pexels 무료 세로 스톡 영상 검색·다운로드 (상업 사용 가능, 출처 표기 불필요). 키/결과 없으면 None."""
import os, pathlib, random, requests

API = "https://api.pexels.com/videos/search"


def fetch(query, dest, used=None):
    key = os.getenv("PEXELS_API_KEY", "").strip()
    if not key or not query:
        return None
    used = used if used is not None else set()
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
