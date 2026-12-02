import json
from pipeline import analyze, instagram


def test_extract_and_rank():
    payload = {"data": {"edges": [
        {"node": {"code": "A", "comment_count": 4998, "like_count": 558, "play_count": 120000,
                  "caption": {"text": "킹 블루베리\n나도"}, "user": {"username": "living"}}},
        {"node": {"code": "B", "comment_count": 3, "like_count": 9, "user": {"username": "living"}}}]}}
    posts = instagram.extract_posts(payload)
    assert posts["A"]["views"] == 120000 and posts["A"]["channel"] == "living"
    assert [p["id"] for p in instagram.top_by_comments(list(posts.values()), 1)] == ["A"]


def test_load_latest_and_compact(tmp_path, monkeypatch):
    import datetime as dt
    monkeypatch.setattr(instagram, "DATA", tmp_path)
    assert instagram.load_latest() == []
    p = tmp_path / "instagram"; p.mkdir()
    (p / f"{dt.date.today().isoformat()}.json").write_text(json.dumps([{"id": "A", "title": "킹 블루베리", "comments": 4998}]))
    refs = instagram.load_latest()
    out = analyze._compact({"anime": [], "general": [], "instagram": refs})
    assert "댓글4,998" in out and "킹 블루베리" in out
