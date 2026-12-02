import json
import pytest
from shorts import collect, plan, render, tracker, config


def test_yesterday_window_kst():
    import datetime as dt
    a, b = collect.yesterday_window(dt.date(2026, 12, 2))
    assert a == "2026-11-30T15:00:00Z" and b == "2026-12-01T15:00:00Z"


def test_rank_dedupes_and_sorts():
    items = [{"id": "a", "views": 5, "comments": 1}, {"id": "b", "views": 9, "comments": 0},
             {"id": "a", "views": 5, "comments": 1}, {"id": "c", "views": 5, "comments": 7}]
    assert [i["id"] for i in collect.rank_videos(items, 3)] == ["b", "c", "a"]


GOOD = json.dumps({"title": "t", "scenes": [{"narration": "n", "subtitle": "s", "image_prompt": "p", "seconds": 99}]})


def test_parse_plan_clamps_and_defaults():
    p = plan.parse_plan("앞말 " + GOOD + " 뒷말")
    assert p["scenes"][0]["seconds"] == 10.0 and p["hook"] == "n"


@pytest.mark.parametrize("bad", ["no json", '{"title":"x"}', '{"title":"x","scenes":[{"narration":"n"}]}'])
def test_parse_plan_rejects(bad):
    with pytest.raises(ValueError):
        plan.parse_plan(bad)


def test_tracker_skips_done(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DATA", tmp_path)
    tracker.mark_done("a", {})
    assert [i["id"] for i in tracker.pending([{"id": "a"}, {"id": "b"}])] == ["b"]


def test_wrap_and_cmd():
    assert render.wrap_subtitle("가나다라 마바사아 자차카타", 6).count("\n") == 2
    cmd = render.clip_cmd("i.jpg", None, "o.mp4", 3, "s.txt")
    assert "anullsrc" in " ".join(cmd) and "1080x1920" in " ".join(cmd)
