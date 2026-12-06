"""업로드된 영상의 훅 점수 기록(data/hook_log.json). 나중에 조회수와 합쳐 임계값을 우리 채널에 맞게 보정하는 데 쓴다.
항목: 날짜·종류·제목·훅 문장·점수(종합/항목별)·플랫폼별 결과·유튜브 video_id(조회수 조인용)."""
import datetime as dt, json, pathlib, re

LOG = pathlib.Path("data/hook_log.json")
MAX = 1000
YT_ID = re.compile(r"(?:v=|youtu\.be/|shorts/)([\w-]{11})")


def load(path=LOG):
    return json.loads(path.read_text()) if path.exists() else []


def entry(s, stamp, results=None):
    from pipeline import hookscore
    hook = hookscore.hook_of(s)
    r = hookscore.score(hook)
    yt = str((results or {}).get("YouTube") or "")
    m = YT_ID.search(yt)
    return {"stamp": stamp, "date": dt.date.today().isoformat(), "kind": s.get("kind"), "title": s.get("title"),
            "hook": hook, "hook_score": r["overall"], "verdict": r["verdict"], "flags": r["flags"],
            "checks": {k: v[0] for k, v in r["checks"].items()},
            "scenes": len(s.get("scenes") or []), "platforms": sorted(k for k, v in (results or {}).items()
                                                                       if v and not str(v).startswith("skip")),
            "youtube_id": m.group(1) if m else None}


def add(s, stamp, results=None, path=LOG):
    """같은 stamp가 있으면 교체, 없으면 맨 뒤에 추가. 기록 실패가 업로드 결과를 막지 않도록 호출 쪽에서 감싼다."""
    items = [i for i in load(path) if i.get("stamp") != stamp]
    items.append(entry(s, stamp, results))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(items[-MAX:], ensure_ascii=False, indent=1))
