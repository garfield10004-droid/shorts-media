"""업로드 예약 시각 조율: 워크플로 cron + 등록부를 KST 주간 시각으로 모아 겹침을 검사한다."""
import re
from dataclasses import dataclass

DAY = 1440
WEEK = 7 * DAY


@dataclass(frozen=True)
class Slot:
    name: str
    minute: int  # KST 하루 중 분 (0~1439)
    days: frozenset  # 월=0 … 일=6


def _parse_dow(field: str, name: str, expr: str) -> set:
    if field in ("*",):
        return set(range(7))
    out = set()
    for part in field.split(","):
        m = re.fullmatch(r"(\d)(?:-(\d))?", part)
        if not m:
            raise ValueError(f"{name}: 지원하지 않는 cron 요일 '{field}' ({expr})")
        a = int(m.group(1))
        b = int(m.group(2)) if m.group(2) else a
        if a > 7 or b > 7 or a > b:
            raise ValueError(f"{name}: 잘못된 cron 요일 '{field}' ({expr})")
        out.update(d % 7 for d in range(a, b + 1))
    return out  # GitHub 기준 0=일


def parse_cron(expr: str, name: str) -> Slot:
    f = expr.split()
    if len(f) != 5 or f[2] != "*" or f[3] != "*":
        raise ValueError(f"{name}: 지원하지 않는 cron 형식 ({expr})")
    if not (f[0].isdigit() and f[1].isdigit()):
        raise ValueError(f"{name}: 분·시는 숫자만 지원합니다 ({expr})")
    utc = int(f[1]) * 60 + int(f[0])
    if int(f[0]) > 59 or int(f[1]) > 23:
        raise ValueError(f"{name}: 잘못된 cron 시각 ({expr})")
    kst = utc + 9 * 60
    shift = kst // DAY
    gh_days = _parse_dow(f[4], name, expr)
    days = {((d - 1) % 7 + shift) % 7 for d in gh_days}  # 0=일 → 월=0, 자정 넘으면 +1일
    return Slot(name, kst % DAY, frozenset(days))


def _points(slot: Slot):
    return [d * DAY + slot.minute for d in slot.days]


def _dist(a: int, b: int) -> int:
    d = abs(a - b) % WEEK
    return min(d, WEEK - d)


def find_conflicts(slots, min_gap: int = 60):
    out = []
    for i, a in enumerate(slots):
        for b in slots[i + 1:]:
            gap = min(_dist(p, q) for p in _points(a) for q in _points(b))
            if gap < min_gap:
                out.append((a.name, b.name, gap))
    return out


def suggest(slots, count: int = 3):
    pts = [p for s in slots for p in _points(s)]
    scored = []
    for minute in range(0, DAY, 5):
        worst = min(
            (_dist(d * DAY + minute, p) for d in range(7) for p in pts), default=WEEK
        )
        scored.append((-worst, minute))
    scored.sort()
    return [f"{m // 60:02d}:{m % 60:02d}" for _, m in scored[:count]]


# ---- 워크플로·등록부 로딩 / CLI ----
import argparse
import glob
import json
import os

_CRON_RE = re.compile(r'^\s*-\s*cron:\s*"([^"]+)"', re.M)


def _stem(name: str) -> str:
    return name.split("#")[0]


def load_workflow_slots(workflows_dir: str):
    slots = []
    for path in sorted(glob.glob(os.path.join(workflows_dir, "*.yml"))):
        stem = os.path.splitext(os.path.basename(path))[0]
        crons = _CRON_RE.findall(open(path, encoding="utf-8").read())
        for i, expr in enumerate(crons, 1):
            name = stem if len(crons) == 1 else f"{stem}#{i}"
            slots.append(parse_cron(expr, name))
    return slots


def load_registry(path: str) -> dict:
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, json.JSONDecodeError) as e:
        raise SystemExit(f"등록부를 읽을 수 없습니다: {path} ({e})")


def collect_slots(workflows_dir: str, registry: dict):
    entries = registry.get("entries", [])
    skip = {e["name"] for e in entries if e.get("uploads") is False}
    slots = [s for s in load_workflow_slots(workflows_dir) if _stem(s.name) not in skip]
    warnings = []
    for e in entries:
        if e.get("uploads") is False:
            continue
        if not e.get("time_kst"):
            warnings.append(f"경고: '{e['name']}'의 업로드 시각(time_kst)이 비어 있어 검사에서 제외됨")
            continue
        h, m = map(int, e["time_kst"].split(":"))
        days = e.get("days", "*")
        slots.append(Slot(e["name"], h * 60 + m, frozenset(range(7) if days == "*" else days)))
    return slots, warnings


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="업로드 예약 시각 겹침 검사")
    ap.add_argument("--min-gap", type=int, default=None)
    ap.add_argument("--suggest", action="store_true")
    ap.add_argument("--workflows", default=".github/workflows")
    ap.add_argument("--registry", default="data/schedule.json")
    a = ap.parse_args(argv)
    registry = load_registry(a.registry)
    min_gap = a.min_gap or registry.get("min_gap_minutes", 60)
    slots, warnings = collect_slots(a.workflows, registry)
    for w in warnings:
        print(w)
    if a.suggest:
        print("비어 있는 시각(KST) 추천:", ", ".join(suggest(slots)))
        return 0
    conflicts = find_conflicts(slots, min_gap)
    for x, y, gap in conflicts:
        print(f"겹침: {x} ↔ {y} ({gap}분 간격, 최소 {min_gap}분 필요)")
    if not conflicts:
        print(f"OK: 업로드 {len(slots)}개 슬롯, 모두 {min_gap}분 이상 간격")
    return 1 if conflicts else 0


if __name__ == "__main__":
    raise SystemExit(main())
