import datetime as dt, json
from pipeline import perf, script


def _log(tmp_path, n):
    """n개 영상: i가 클수록 조회수가 높고, 상위 영상은 시청자 지목(ADDRESS) 점수가 높다."""
    items = []
    for i in range(n):
        items.append({"stamp": f"s{i}", "date": "2026-12-01", "kind": "life" if i % 2 else "react",
                      "title": f"제목 {i}" + ("?" if i >= n - 2 else ""), "hook": f"훅 {i}",
                      "hook_score": 40 + i, "verdict": "OK",
                      "checks": {"LENGTH": 100, "SPECIFICITY": 60, "STAKES": 20, "FRONTLOAD": 100,
                                 "ADDRESS": 100 if i >= n - 2 else 35},
                      "youtube_id": f"vid{i:08d}"})
    p = tmp_path / "hook_log.json"
    p.write_text(json.dumps(items, ensure_ascii=False))
    return p


def _fetch(views):
    return lambda ids: {i: {"views": views(i), "likes": 1, "comments": 0, "published": "2026-12-01T03:00:00Z"}
                        for i in ids}


def test_views_compared_at_same_age(tmp_path):
    log, p = _log(tmp_path, 1), tmp_path / "perf.json"
    perf.refresh(dt.date(2026, 12, 2), _fetch(lambda i: 50), log, p)   # 1일차
    assert perf.views_at(json.loads(p.read_text())["vid00000000"]) is None
    perf.refresh(dt.date(2026, 12, 4), _fetch(lambda i: 300), log, p)  # 3일차
    perf.refresh(dt.date(2026, 12, 9), _fetch(lambda i: 900), log, p)  # 8일차
    rec = json.loads(p.read_text())["vid00000000"]
    assert perf.views_at(rec) == 300 and rec["views"] == 900 and len(rec["history"]) == 3


def test_small_sample_gives_no_traits_and_no_prompt(tmp_path):
    log, p = _log(tmp_path, 3), tmp_path / "perf.json"
    d = perf.refresh(dt.date(2026, 12, 5), _fetch(lambda i: int(i[3:]) * 100), log, p)
    res = perf.analyze(d)
    assert res["samples"] == 3 and not res["ready"] and res["traits"] == []
    ins = tmp_path / "ins.json"; ins.write_text(json.dumps(res))
    assert perf.prompt_block("life", ins) == ""


def test_traits_found_and_fed_to_prompt(tmp_path):
    log, p = _log(tmp_path, 8), tmp_path / "perf.json"
    d = perf.refresh(dt.date(2026, 12, 5), _fetch(lambda i: (int(i[3:]) + 1) * 1000), log, p)
    res = perf.analyze(d, dt.date(2026, 12, 5))
    assert res["ready"] and res["top_n"] == 2
    assert any("시청자에게 직접" in t for t in res["traits"])
    assert any("질문형" in t for t in res["traits"])
    assert res["hook_score_corr"] == 1.0
    assert res["top_examples"][0]["hook"] == "훅 7" and res["bottom_examples"][0]["hook"] == "훅 0"
    res["patterns"] = ["첫 문장을 질문으로"]
    ins = tmp_path / "ins.json"; ins.write_text(json.dumps(res, ensure_ascii=False))
    block = perf.prompt_block("life", ins)
    assert "시청자에게 직접" in block and "첫 문장을 질문으로" in block and "'훅 0'" in block and "(life)" in block


def test_summarize_uses_llm_only_when_ready():
    calls = []
    ask = lambda prompt, max_tokens: calls.append(prompt) or {"patterns": ["a", "b"]}
    assert perf.summarize({"ready": False}, ask) == [] and not calls
    res = {"ready": True, "top_examples": [{"title": "t", "hook": "h", "views": 10}],
           "bottom_examples": [{"title": "u", "hook": "g", "views": 1}]}
    assert perf.summarize(res, ask) == ["a", "b"] and "3일차" in calls[0]


def test_script_prompt_includes_own_performance(monkeypatch):
    monkeypatch.setattr(perf, "prompt_block", lambda kind=None, path=None: "\n우리 채널 실제 성과: 질문형 훅")
    seen = []
    good = {"topic": "t", "title": "t", "scenes": [{"narration": "이거 안 챙기면 3만원 날려요"}] * 5}

    def fake(prompt, max_tokens=6000, tries=3):
        seen.append(prompt)
        return {"candidates": [good]} if len(seen) == 1 else dict(good)
    monkeypatch.setattr(script, "_ask", fake)
    script.generate_from_template({}, 1, "comic")
    assert all("우리 채널 실제 성과" in s for s in seen)


def test_prompt_block_failure_does_not_break_script(monkeypatch):
    def boom(kind=None, path=None):
        raise ValueError("깨진 파일")
    monkeypatch.setattr(perf, "prompt_block", boom)
    assert script._own_perf("life") == ""
