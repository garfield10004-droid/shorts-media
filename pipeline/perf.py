"""우리 영상 성과 루프: hook_log.json 의 youtube_id 로 조회수를 모아(data/perf.json),
조회수 상위 영상의 공통점을 뽑고(data/insights.json), 대본 프롬프트에 붙일 문단을 만든다.

- 조회수는 공개 API 키(YOUTUBE_API_KEY, videos.list statistics)로 읽는다. OAuth 권한 추가 불필요.
- 영상마다 날짜별 조회수 스냅숏을 남기고, 업로드 후 AGE_DAYS일 시점 조회수로 비교한다(나이가 다른 영상을 공정하게 비교).
- 표본이 MIN_SAMPLES 편 미만이면 공통점을 만들지 않는다(우연을 규칙으로 굳히지 않기 위해).
  python -m pipeline.perf          # 조회수 갱신 + 분석 + 요약 출력
"""
import datetime as dt, json, os, pathlib, statistics

from pipeline import hooklog

PERF = pathlib.Path("data/perf.json")
INSIGHTS = pathlib.Path("data/insights.json")
API = "https://www.googleapis.com/youtube/v3"
AGE_DAYS = 3        # 비교 기준: 업로드 3일차 조회수
MIN_SAMPLES = 6     # 이보다 적으면 공통점 분석 생략
TOP_SHARE = 0.3     # 상위 30% = '잘된 영상'
CHECK_GAP = 10      # 상위/나머지 훅 항목 평균 차이가 이 이상일 때만 공통점으로 채택
CHECK_KO = {"LENGTH": "훅 길이 8~22자", "SPECIFICITY": "숫자·고유명사로 구체적", "STAKES": "손해·반전 등 긴장 요소",
            "FRONTLOAD": "핵심 단어를 문장 앞에", "ADDRESS": "시청자에게 직접 말 걸기(질문·~세요)"}


def _load(path, default):
    return json.loads(path.read_text()) if path.exists() else default


def _save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1))


def fetch_stats(ids, key=None, get=None):
    """video_id 목록 → {id: {views, likes, comments, published}}. 삭제·비공개 영상은 빠진다."""
    import requests
    key = key or os.getenv("YOUTUBE_API_KEY")
    if not key:
        raise RuntimeError("YOUTUBE_API_KEY 가 필요합니다")
    get = get or requests.get
    out = {}
    for i in range(0, len(ids), 50):
        r = get(f"{API}/videos", params={"part": "statistics,snippet", "id": ",".join(ids[i:i + 50]), "key": key},
                timeout=30)
        r.raise_for_status()
        for it in r.json().get("items", []):
            st = it.get("statistics", {})
            out[it["id"]] = {"views": int(st.get("viewCount", 0)), "likes": int(st.get("likeCount", 0)),
                             "comments": int(st.get("commentCount", 0)),
                             "published": it.get("snippet", {}).get("publishedAt")}
    return out


def _age(published, today):
    try:
        return (today - dt.date.fromisoformat(published[:10])).days
    except (TypeError, ValueError):
        return None


def views_at(rec, days=AGE_DAYS):
    """업로드 후 days일 이상 지난 첫 스냅숏의 조회수. 아직 그 나이가 안 됐으면 None."""
    pub = rec.get("published") or rec.get("date")
    for d in sorted(rec.get("history", {})):
        a = _age(pub, dt.date.fromisoformat(d))
        if a is not None and a >= days:
            return rec["history"][d]
    return None


def refresh(today=None, fetch=fetch_stats, log_path=hooklog.LOG, path=PERF):
    """hook_log 의 영상 조회수를 오늘 날짜 스냅숏으로 기록. 하루 여러 번 돌아도 같은 날은 덮어쓴다."""
    today = today or dt.date.today()
    perf = _load(path, {})
    log = [e for e in hooklog.load(log_path) if e.get("youtube_id")]
    for e in log:
        rec = perf.setdefault(e["youtube_id"], {})
        rec.update({k: e.get(k) for k in ("stamp", "date", "kind", "title", "hook", "hook_score", "verdict", "checks")})
    # 30일 넘은 영상은 3일차 값이 이미 정해졌으니 더 부르지 않는다
    ids = [i for i, r in perf.items() if (_age(r.get("published") or r.get("date"), today) or 0) <= 30]
    stats = fetch(ids) if ids else {}
    for vid, s in stats.items():
        rec = perf[vid]
        rec.update({k: s[k] for k in ("views", "likes", "comments")})
        rec["published"] = s.get("published") or rec.get("published")
        rec.setdefault("history", {})[today.isoformat()] = s["views"]
    _save(path, perf)
    return perf


def _mean(xs):
    return round(statistics.mean(xs), 1) if xs else None


def _rank_corr(xs, ys):
    """스피어만 순위 상관(동점은 평균 순위). 표본 3개 미만이면 None."""
    if len(xs) < 3:
        return None

    def ranks(v):
        order = sorted(range(len(v)), key=lambda i: v[i])
        r = [0.0] * len(v)
        i = 0
        while i < len(order):
            j = i
            while j + 1 < len(order) and v[order[j + 1]] == v[order[i]]:
                j += 1
            for k in range(i, j + 1):
                r[order[k]] = (i + j) / 2
            i = j + 1
        return r
    rx, ry = ranks(xs), ranks(ys)
    try:
        return round(statistics.correlation(rx, ry), 2)
    except statistics.StatisticsError:
        return None


def _title_traits(rows):
    n = len(rows) or 1
    return {"avg_title_len": _mean([len(r.get("title") or "") for r in rows]),
            "question_share": round(sum("?" in (r.get("title") or "") for r in rows) / n, 2),
            "number_share": round(sum(any(c.isdigit() for c in (r.get("title") or "")) for r in rows) / n, 2)}


def analyze(perf, today=None):
    """3일차 조회수로 상위/나머지를 나눠 차이를 숫자로 정리. LLM 없이 결정적으로 계산한다."""
    rows = []
    for vid, r in perf.items():
        v = views_at(r)
        if v is not None:
            rows.append(dict(r, id=vid, v3=v))
    rows.sort(key=lambda r: -r["v3"])
    res = {"date": (today or dt.date.today()).isoformat(), "age_days": AGE_DAYS, "samples": len(rows),
           "ready": len(rows) >= MIN_SAMPLES, "traits": [], "avoid": []}
    if not rows:
        return res
    res["median_views"] = statistics.median(r["v3"] for r in rows)
    res["by_kind"] = {k: {"n": len(g), "avg_views": _mean([r["v3"] for r in g])}
                      for k in sorted({r.get("kind") or "?" for r in rows})
                      for g in [[r for r in rows if (r.get("kind") or "?") == k]]}
    scored = [r for r in rows if r.get("hook_score") is not None]
    res["hook_score_corr"] = _rank_corr([r["hook_score"] for r in scored], [r["v3"] for r in scored])
    res["top_examples"] = [{"title": r.get("title"), "hook": r.get("hook"), "views": r["v3"], "kind": r.get("kind")}
                           for r in rows[:3]]
    res["bottom_examples"] = [{"title": r.get("title"), "hook": r.get("hook"), "views": r["v3"], "kind": r.get("kind")}
                              for r in rows[-3:][::-1]] if len(rows) >= 6 else []
    if not res["ready"]:
        return res
    k = max(2, round(len(rows) * TOP_SHARE))
    top, rest = rows[:k], rows[k:]
    res["top_n"] = k
    checks = {}
    for c in CHECK_KO:
        a = [r["checks"][c] for r in top if (r.get("checks") or {}).get(c) is not None]
        b = [r["checks"][c] for r in rest if (r.get("checks") or {}).get(c) is not None]
        if a and b:
            checks[c] = {"top": _mean(a), "rest": _mean(b)}
            gap = checks[c]["top"] - checks[c]["rest"]
            if gap >= CHECK_GAP:
                res["traits"].append(f"{CHECK_KO[c]} (훅 항목 점수 상위 {checks[c]['top']:.0f} vs 나머지 {checks[c]['rest']:.0f})")
            elif gap <= -CHECK_GAP:
                res["avoid"].append(f"{CHECK_KO[c]}에 기대는 것은 우리 채널에선 효과가 없었음 "
                                    f"(상위 {checks[c]['top']:.0f} vs 나머지 {checks[c]['rest']:.0f})")
    res["checks"] = checks
    tt, rt = _title_traits(top), _title_traits(rest)
    res["titles"] = {"top": tt, "rest": rt}
    if tt["question_share"] - rt["question_share"] >= 0.3:
        res["traits"].append(f"제목이 질문형 (상위 {tt['question_share']:.0%} vs 나머지 {rt['question_share']:.0%})")
    if tt["number_share"] - rt["number_share"] >= 0.3:
        res["traits"].append(f"제목에 숫자 (상위 {tt['number_share']:.0%} vs 나머지 {rt['number_share']:.0%})")
    if tt["avg_title_len"] and rt["avg_title_len"] and abs(tt["avg_title_len"] - rt["avg_title_len"]) >= 6:
        res["traits"].append(f"제목 길이 약 {tt['avg_title_len']:.0f}자 (나머지 평균 {rt['avg_title_len']:.0f}자)")
    kinds = sorted(res["by_kind"].items(), key=lambda kv: -(kv[1]["avg_views"] or 0))
    if len(kinds) >= 2 and kinds[0][1]["n"] >= 2:
        res["best_kind"] = kinds[0][0]
    return res


LLM_PROMPT = """아래는 우리 쇼츠 채널의 실제 성과다(업로드 {age}일차 조회수 기준). 잘된 영상과 안 된 영상의 제목·첫 문장(훅)만 보고,
잘된 쪽에 반복되는 형식 차이를 3~5개 짧은 한국어 지시문으로 써라(예: '첫 문장을 손해 금액으로 시작').
소재 자체(특정 주제)를 베끼라는 지시는 쓰지 말고, 형식·어조·구성만. 근거가 약하면 더 적게 써도 된다.
JSON만 출력: {{"patterns":["..."]}}
잘된 영상:
{top}
안 된 영상:
{bottom}"""


def summarize(res, ask=None):
    """표본이 충분할 때 Claude 로 형식 패턴 3~5개를 뽑는다(하루 1번). 실패하면 숫자 분석만 쓴다."""
    if not res.get("ready") or not res.get("bottom_examples"):
        return []
    if ask is None:
        from pipeline.jsonutil import ask_json as ask
    fmt = lambda xs: "\n".join(f"- {x['title']} / 훅: {x['hook']} ({x['views']:,}회)" for x in xs)
    out = ask(LLM_PROMPT.format(age=AGE_DAYS, top=fmt(res["top_examples"]), bottom=fmt(res["bottom_examples"])),
              max_tokens=2000)
    return [str(p) for p in (out.get("patterns") or [])][:5]


def update(today=None, fetch=fetch_stats, ask=None, use_llm=True):
    """조회수 갱신 → 분석 → data/insights.json 저장. 같은 날 이미 LLM 요약이 있으면 재사용."""
    perf = refresh(today, fetch)
    res = analyze(perf, today)
    old = _load(INSIGHTS, {})
    if old.get("date") == res["date"] and old.get("samples") == res["samples"] and old.get("patterns"):
        res["patterns"] = old["patterns"]
    elif ask or (use_llm and os.getenv("ANTHROPIC_API_KEY")):
        try:
            res["patterns"] = summarize(res, ask)
        except Exception as e:
            print("성과 패턴 요약 실패(숫자 분석만 사용):", str(e)[:300])
    _save(INSIGHTS, res)
    return res


def prompt_block(kind=None, path=INSIGHTS):
    """대본 프롬프트에 붙일 '우리 채널 성과' 문단. 데이터가 없거나 부족하면 빈 문자열."""
    res = _load(path, {})
    if not res.get("ready"):
        return ""
    lines = [f"\n우리 채널 실제 성과(최근 {res['samples']}편, 업로드 {res['age_days']}일차 조회수 기준). "
             "아래 규칙과 충돌하면 규칙이 우선이고, 소재가 아니라 형식만 참고하라:"]
    if res.get("traits"):
        lines.append("- 조회수 상위 영상의 공통점: " + "; ".join(res["traits"]))
    if res.get("patterns"):
        lines.append("- 상위 영상에서 반복된 형식: " + "; ".join(res["patterns"]))
    if res.get("avoid"):
        lines.append("- 참고: " + "; ".join(res["avoid"]))
    top = [x for x in res.get("top_examples", []) if x.get("hook")]
    if top:
        lines.append("- 잘된 훅 예: " + " / ".join(f"'{x['hook']}'" for x in top))
    bot = [x for x in res.get("bottom_examples", []) if x.get("hook")]
    if bot:
        lines.append("- 안 된 훅 예(이런 식은 피하라): " + " / ".join(f"'{x['hook']}'" for x in bot))
    bk = (res.get("by_kind") or {}).get(kind)
    if kind and bk and res.get("median_views"):
        lines.append(f"- 이 유형({kind})의 평균 조회수 {bk['avg_views']:,.0f}회, 채널 중앙값 {res['median_views']:,.0f}회.")
    return "\n".join(lines) if len(lines) > 1 else ""


def report(res):
    print(f"성과 분석: 측정 {res['samples']}편 (업로드 {res['age_days']}일차 기준, 분석 최소 {MIN_SAMPLES}편)")
    for x in res.get("top_examples", []):
        print(f"  상위 {x['views']:>7,}회 [{x.get('kind')}] {x.get('title')}")
    if res.get("hook_score_corr") is not None:
        print("  훅 점수와 조회수 순위 상관:", res["hook_score_corr"])
    for t in res.get("traits", []) + res.get("patterns", []):
        print("  공통점:", t)
    if not res.get("ready"):
        print("  표본 부족: 공통점 분석과 대본 반영은 아직 하지 않음")


if __name__ == "__main__":
    report(update())
