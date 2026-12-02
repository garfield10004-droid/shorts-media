"""Shared helpers: paths, channel config, permission tracker I/O."""
import csv
import os
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
TRACKER = ROOT / "permissions" / "tracker.csv"
TEMPLATES = ROOT / "permissions" / "templates"
FIELDS = [
    "id", "platform", "creator_handle", "video_url", "lang", "status",
    "requested_at", "replied_at", "proof", "local_file", "credit_text", "notes",
]
STATUSES = ["candidate", "requested", "granted", "denied", "no_reply", "revoked"]
STATUS_KO = {
    "candidate": "후보", "requested": "요청함", "granted": "허락",
    "denied": "거절", "no_reply": "무응답", "revoked": "철회",
}

FONT_CANDIDATES = [
    "C:/Windows/Fonts/malgunbd.ttf",
    "C:/Windows/Fonts/malgun.ttf",
    "/System/Library/Fonts/AppleSDGothicNeo.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
    "/usr/share/fonts/noto-cjk/NotoSansCJK-Bold.ttc",
    "/usr/share/fonts/truetype/nanum/NanumGothicBold.ttf",
    "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
]


def load_channel():
    path = ROOT / "channel.yaml"
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def find_font(channel):
    configured = (channel.get("font") or "").strip()
    if configured:
        if not os.path.exists(configured):
            raise SystemExit(f"channel.yaml의 font 경로가 없습니다: {configured}")
        return configured
    for cand in FONT_CANDIDATES:
        if os.path.exists(cand):
            return cand
    raise SystemExit("한글 폰트를 찾지 못했습니다. channel.yaml의 font에 경로를 지정해 주세요.")


def read_tracker(path=TRACKER):
    if not path.exists():
        return []
    with open(path, encoding="utf-8", newline="") as f:
        return [dict(r) for r in csv.DictReader(f)]


def write_tracker(rows, path=TRACKER):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k, "") for k in FIELDS})


def get_row(rows, clip_id):
    for r in rows:
        if r["id"] == clip_id:
            return r
    raise SystemExit(f"관리표에 없는 id입니다: {clip_id}")


def resolve(path_str):
    p = Path(path_str)
    return p if p.is_absolute() else ROOT / p
