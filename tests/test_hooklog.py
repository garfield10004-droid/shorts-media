import json
from pipeline import hooklog


S = {"kind": "travel", "title": "제주 숙소", "scenes": [{"narration": "제주 숙소 3곳, 절대 피하세요"}] * 5}


def test_add_records_score_and_youtube_id(tmp_path):
    p = tmp_path / "log.json"
    hooklog.add(S, "2026-12-06_1200", {"YouTube ".strip(): "https://youtu.be/abcDEF12345", "TikTok": "skip: no key"}, p)
    e = hooklog.load(p)[0]
    assert e["youtube_id"] == "abcDEF12345" and e["hook_score"] > 0 and e["platforms"] == ["YouTube"]
    assert set(e["checks"]) == {"LENGTH", "SPECIFICITY", "STAKES", "FRONTLOAD", "ADDRESS"}


def test_same_stamp_replaced_and_capped(tmp_path, monkeypatch):
    p = tmp_path / "log.json"
    hooklog.add(S, "a", {}, p); hooklog.add(S, "a", {}, p); hooklog.add(S, "b", {}, p)
    assert [i["stamp"] for i in hooklog.load(p)] == ["a", "b"]
    monkeypatch.setattr(hooklog, "MAX", 2)
    hooklog.add(S, "c", {}, p)
    assert [i["stamp"] for i in hooklog.load(p)] == ["b", "c"]
