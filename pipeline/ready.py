"""미리 써 둔 대본: 매일 아침 Claude 루틴(구독 사용량)이 data/ready/ 에 대본을 써 두면
봇은 Anthropic API 대신 그 파일을 쓴다. 파일이 없거나 형식이 틀리면 지금처럼 API 로 쓴다.

파일 (날짜는 한국 시간):
  data/ready/YYYY-MM-DD-daily.json   매일 쇼츠(슬롯1) 대본 1개
  data/ready/YYYY-MM-DD-travel.json  여행 쇼츠 대본 1개, "item_id" 가 대기열 첫 상품과 같아야 씀
업로드까지 끝난 파일은 data/ready/used/ 로 옮겨 다시 쓰지 않는다.

루틴용 명령:
  python -m pipeline.ready prompt daily|travel   대본 작성 지시문(규칙·데이터 포함)을 출력
  python -m pipeline.ready check FILE            형식 검사 + 훅 점수 출력(문제 있으면 종료코드 1)
"""
import datetime as dt, json, pathlib, sys

READY = pathlib.Path("data/ready")
KST = dt.timezone(dt.timedelta(hours=9))
KINDS = ("daily", "travel")


def today():
    return dt.datetime.now(KST).date().isoformat()


def path(kind, date=None):
    return READY / f"{date or today()}-{kind}.json"


def problems(s, kind):
    """대본 형식 문제 목록(비면 통과). 봇이 그리는 데 필요한 키만 본다."""
    out = []
    if not isinstance(s, dict):
        return ["JSON 객체가 아님"]
    for k in ("title", "character", "scenes", "hashtags") + (("product_keyword",) if kind == "daily" else ()):
        if not s.get(k):
            out.append(f"{k} 없음")
    if kind == "travel" and not s.get("item_id"):
        out.append("item_id 없음")
    sc = s.get("scenes") or []
    if not 4 <= len(sc) <= 9:
        out.append(f"장면 수 {len(sc)}개 (4~9개여야 함)")
    for i, x in enumerate(sc, 1):
        miss = [k for k in ("narration", "caption", "image") if not (isinstance(x, dict) and x.get(k))]
        if miss:
            out.append(f"{i}번 장면에 {', '.join(miss)} 없음")
    if not isinstance(s.get("hashtags"), list):
        out.append("hashtags 가 목록이 아님")
    return out


def take(kind, item=None, date=None):
    """오늘 파일이 있고 형식이 맞으면 대본을 돌려주고 used/ 로 옮긴다. 없으면 None (API 로 대체)."""
    f = path(kind, date)
    if not f.exists():
        print(f"미리 쓴 대본 없음: {f} → API 로 작성")
        return None
    try:
        s = json.loads(f.read_text())
    except Exception as e:
        print(f"::warning::미리 쓴 대본을 읽지 못함({f}): {e} → API 로 작성")
        return None
    bad = problems(s, kind)
    if kind == "travel" and item is not None:
        from pipeline.travel import _id
        if s.get("item_id") != _id(item):
            bad.append(f"상품이 다름(파일 {s.get('item_id')!r}, 오늘 {_id(item)!r})")
    if bad:
        print(f"::warning::미리 쓴 대본 형식 문제({f}): {'; '.join(bad)} → API 로 작성")
        return None
    s["ready_file"] = str(f)
    from pipeline import hookscore
    r = hookscore.score(hookscore.hook_of(s))
    s["hook_score"] = {"overall": r["overall"], "verdict": r["verdict"], "flags": r["flags"]}
    s["kind"] = {"daily": "life", "travel": "travel"}[kind]
    s["source"] = "ready"
    if kind == "travel" and item is not None:
        s["product_keyword"] = item.get("keyword") or item["name"]
    print(f"미리 쓴 대본 사용: {f.name} (훅 점수 {r['overall']:.0f} {r['verdict']})")
    return s


def mark_used(s):
    """업로드가 끝난 대본 파일을 used/ 로 옮겨 다시 쓰지 않게 한다."""
    f = pathlib.Path(s.get("ready_file") or "")
    if f.is_file():
        (READY / "used").mkdir(parents=True, exist_ok=True)
        f.rename(READY / "used" / f.name)


# ---------- 루틴용 지시문 ----------
def _latest_trends():
    files = sorted(pathlib.Path("data/trends").glob("*.json"))
    return json.loads(files[-1].read_text()) if files else None


def prompt(kind):
    from pipeline import script as scr, analyze
    out = path(kind)
    if kind == "daily":
        trends = _latest_trends()
        if not trends:
            raise SystemExit("data/trends 에 인기 영상 데이터가 없습니다.")
        desc = scr.KINDS[1][2]
        return (f"[매일 쇼츠 대본] 결과 파일: {out}\n\n"
                "1단계: 아래 인기 영상 데이터로 형식 틀을 정리한다. 이 틀은 참고용이며 파일로 쓰거나 출력하지 않는다.\n"
                + analyze.PROMPT + analyze._compact(trends)
                + f"\n\n2단계: 그 형식 틀의 후킹·소재·톤을 따라 '{desc}'을(를) 서로 다른 아이디어로 3개 쓴다.\n"
                f"규칙:\n{scr.COMIC_RULES}\n\n"
                "3단계: 첫 3초 훅과 반전이 가장 강한 하나를 골라 약한 문장과 군더더기를 고쳐 최종본으로 다듬는다.\n"
                f"최종본 하나만 이 형식의 JSON 으로 위 결과 파일에 저장한다:\n{scr.COMIC_SCHEMA}\n\n"
                f"4단계: python -m pipeline.ready check {out} 를 실행해 문제가 없을 때까지 고친다. "
                "훅 점수가 낮다고 나오면 첫 장면을 고쳐 다시 검사한다.")
    if kind == "travel":
        from pipeline import travel
        item = travel.next_item()  # 검색 없이 대기열만 본다
        if not item:
            raise SystemExit("data/travel_queue.json 에 다음 상품이 없습니다. 오늘 여행 대본은 건너뜁니다.")
        rules = "\n".join(l for l in scr.COMIC_RULES.splitlines()
                          if not l.startswith("- 마지막 장면에서만")) + "\n" + scr.TRAVEL_EXTRA
        facts = json.dumps({k: item.get(k) for k in ("name", "price", "points", "region", "desc") if item.get(k)},
                           ensure_ascii=False)
        schema = scr.COMIC_SCHEMA[:-1] + f',"item_id":"{travel._id(item)}"}}'
        return (f"[여행 쇼츠 대본] 결과 파일: {out}\n\n"
                "1단계: 아래 상품을 소개하는 쇼츠 대본 후보를 서로 다른 훅으로 3개 쓴다.\n"
                f"규칙:\n{rules}\n상품 정보:\n{facts}\n\n"
                "2단계: 첫 3초 훅이 가장 강한 하나를 골라 다듬되, 상품 정보에 없는 사실이 있으면 삭제한다.\n"
                f"최종본 하나만 이 형식의 JSON 으로 위 결과 파일에 저장한다(item_id 는 그대로):\n{schema}\n\n"
                f"3단계: python -m pipeline.ready check {out} 를 실행해 문제가 없을 때까지 고친다.")
    raise SystemExit(f"알 수 없는 종류: {kind} (daily, travel 중 하나)")


def check(file):
    f = pathlib.Path(file)
    kind = "travel" if f.name.endswith("-travel.json") else "daily"
    try:
        s = json.loads(f.read_text())
    except Exception as e:
        print("JSON 오류:", e); return 1
    bad = problems(s, kind)
    if kind == "travel":
        from pipeline import travel
        item = travel.next_item()
        if not item or s.get("item_id") != travel._id(item):
            bad.append("item_id 가 대기열 첫 상품과 다름")
    from pipeline import hookscore
    if not bad:
        r = hookscore.score(hookscore.hook_of(s))
        print(f"훅 점수 {r['overall']:.0f} {r['verdict']} {r['flags']}")
    for b in bad:
        print("문제:", b)
    print("통과" if not bad else "고칠 것이 있습니다")
    return 1 if bad else 0


if __name__ == "__main__":
    cmd = sys.argv[1:] or ["help"]
    if cmd[0] == "prompt" and len(cmd) == 2:
        print(prompt(cmd[1]))
    elif cmd[0] == "check" and len(cmd) == 2:
        sys.exit(check(cmd[1]))
    else:
        print(__doc__)
