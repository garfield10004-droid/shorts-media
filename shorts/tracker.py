"""영상 속 '제작 완료 체크박스' 시트 역할: 이미 만든 레퍼런스는 건너뜀."""
import json
from . import config

PATH = lambda: config.DATA / "state.json"


def load():
    p = PATH()
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {"done": {}}


def is_done(ref_id):
    return ref_id in load()["done"]


def mark_done(ref_id, info):
    st = load()
    st["done"][ref_id] = info
    config.DATA.mkdir(parents=True, exist_ok=True)
    PATH().write_text(json.dumps(st, ensure_ascii=False, indent=2), encoding="utf-8")


def pending(items):
    st = load()["done"]
    return [i for i in items if i["id"] not in st]
