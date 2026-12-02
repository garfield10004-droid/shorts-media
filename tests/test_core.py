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


def test_instagram_extract_and_rank():
    from shorts import instagram
    payload = {"data": {"edges": [
        {"node": {"code": "A", "comment_count": 4998, "like_count": 558, "play_count": 120000,
                  "caption": {"text": "킹 블루베리\n나도"}, "user": {"username": "living"}}},
        {"node": {"code": "B", "comment_count": 3, "like_count": 9, "user": {"username": "living"}}}]}}
    posts = instagram.extract_posts(payload)
    assert posts["A"]["views"] == 120000 and posts["A"]["channel"] == "living"
    top = instagram.top_by_comments(list(posts.values()), per_account=1)
    assert [p["id"] for p in top] == ["A"]


def test_rank_by_comments():
    items = [{"id": "a", "views": 9, "comments": 1}, {"id": "b", "views": 1, "comments": 5}]
    assert collect.rank_videos(items, 1, by_comments=True)[0]["id"] == "b"


META = {"title": "제목", "description": "설명", "tags": ["#a", "#b"], "disclosure": "광고"}


def test_build_text_forces_disclosure():
    from shorts import upload
    assert "광고" in upload.build_text(META) and upload.build_text(META).count("광고") == 1
    assert upload.build_text(META, 5) == upload.build_text(META)[:5]


def test_yt_snippet_adds_shorts_tag():
    from shorts import upload
    sn = upload.yt_snippet(META)
    assert sn["snippet"]["title"].endswith("#Shorts") and sn["snippet"]["tags"] == ["a", "b"]


def test_tiktok_chunks_and_private_default(monkeypatch):
    from shorts import upload
    monkeypatch.delenv("TIKTOK_PRIVACY", raising=False)
    b = upload.tiktok_init_body(META, 25 * 1024 * 1024)
    assert b["source_info"]["total_chunk_count"] == 3 and b["post_info"]["privacy_level"] == "SELF_ONLY"


def test_upload_all_isolates_failures(monkeypatch):
    from shorts import upload
    monkeypatch.setitem(upload.UPLOADERS, "youtube", lambda v, m: {"platform": "youtube", "id": "x"})
    monkeypatch.setitem(upload.UPLOADERS, "tiktok", lambda v, m: 1 / 0)
    r = upload.upload_all("v.mp4", META, ["tiktok", "youtube"])
    assert "error" in r[0] and r[1]["id"] == "x"
