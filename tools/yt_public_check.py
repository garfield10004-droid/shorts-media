"""예약 업로드한 유튜브 영상이 공개됐는지 확인 (코 PC 없이, 저장소 시크릿 YOUTUBE_API_KEY 로).

API 키로 videos.list 를 부르면 공개(public) 영상만 돌아온다. 그래서 돌아오지 않은 id = 아직 공개 안 됨(비공개·예약·삭제).
사용: python tools/yt_public_check.py ID1,ID2,...   (주소를 넣어도 됨)
출력 마지막 줄: 'RESULT {"public": [...], "missing": [...]}'  → 루틴이 이 줄만 읽으면 된다.
"""
import json, os, re, sys, urllib.parse, urllib.request


def ids_of(text):
    out = []
    for part in re.split(r"[,\s]+", text.strip()):
        m = re.search(r"(?:shorts/|v=|youtu\.be/)([\w-]{11})", part)
        vid = m.group(1) if m else part
        if re.fullmatch(r"[\w-]{11}", vid) and vid not in out:
            out.append(vid)
    return out


def check(ids, key, fetch=None):
    fetch = fetch or (lambda u: json.load(urllib.request.urlopen(u, timeout=30)))
    public = []
    for i in range(0, len(ids), 50):
        q = urllib.parse.urlencode({"part": "status", "id": ",".join(ids[i:i + 50]), "key": key})
        for it in fetch("https://www.googleapis.com/youtube/v3/videos?" + q).get("items", []):
            if it.get("status", {}).get("privacyStatus") == "public":
                public.append(it["id"])
    return {"public": [v for v in ids if v in public], "missing": [v for v in ids if v not in public]}


def main(argv):
    key = os.getenv("YOUTUBE_API_KEY", "").strip()
    ids = ids_of(" ".join(argv[1:]))
    if not key or not ids:
        print("YOUTUBE_API_KEY 와 영상 id 가 필요합니다"); return 2
    r = check(ids, key)
    for v in r["public"]:
        print(f"공개   https://youtube.com/shorts/{v}")
    for v in r["missing"]:
        print(f"빠짐   https://youtube.com/shorts/{v}  (아직 공개 안 됨)")
    print("RESULT " + json.dumps(r))
    return 0          # 빠진 게 있어도 빨간 X 는 내지 않음 (check-tokens 와 같은 방식)


if __name__ == "__main__":
    sys.exit(main(sys.argv))
