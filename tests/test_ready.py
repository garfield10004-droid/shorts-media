import json
from pipeline import ready, travel

SCENE = {"narration": "냉장고를 열었는데 그게 사라졌다", "caption": "[사라진] 반찬", "bubble": "헉", "sfx": "",
         "image": "the main character opens a fridge, shocked, close-up", "fx": "zoom"}


def script(**kw):
    s = {"title": "사라진 반찬의 비밀", "character": "a woman in her 30s, short bob, gray hoodie",
         "scenes": [SCENE] * 6, "product_keyword": "밀폐용기", "hashtags": ["#일상", "#반찬"]}
    s.update(kw)
    return s


def setup(tmp_path, monkeypatch):
    monkeypatch.setattr(ready, "READY", tmp_path / "ready")
    (tmp_path / "ready").mkdir()
    monkeypatch.setattr(travel, "QUEUE", tmp_path / "q.json")
    monkeypatch.setattr(travel, "DONE", tmp_path / "d.json")


def test_missing_file_falls_back(tmp_path, monkeypatch):
    setup(tmp_path, monkeypatch)
    assert ready.take("daily", date="2026-12-15") is None


def test_daily_taken_and_marked_used_after_upload(tmp_path, monkeypatch):
    setup(tmp_path, monkeypatch)
    f = ready.path("daily", "2026-12-15")
    f.write_text(json.dumps(script(), ensure_ascii=False))
    s = ready.take("daily", date="2026-12-15")
    assert s["kind"] == "life" and s["source"] == "ready" and "hook_score" in s
    assert f.exists()  # 업로드 전에는 그대로 둔다
    ready.mark_used(s)
    assert not f.exists() and (tmp_path / "ready" / "used" / f.name).exists()


def test_bad_format_falls_back(tmp_path, monkeypatch):
    setup(tmp_path, monkeypatch)
    ready.path("daily", "2026-12-15").write_text(json.dumps(script(scenes=[SCENE] * 2)))
    assert ready.take("daily", date="2026-12-15") is None
    ready.path("daily", "2026-12-15").write_text("{not json")
    assert ready.take("daily", date="2026-12-15") is None


def test_travel_must_match_item(tmp_path, monkeypatch):
    setup(tmp_path, monkeypatch)
    item = {"id": "coupang:1", "name": "제주 패키지", "keyword": "제주"}
    ready.path("travel", "2026-12-15").write_text(json.dumps(script(item_id="coupang:2")))
    assert ready.take("travel", item, date="2026-12-15") is None
    ready.path("travel", "2026-12-15").write_text(json.dumps(script(item_id="coupang:1")))
    s = ready.take("travel", item, date="2026-12-15")
    assert s["kind"] == "travel" and s["product_keyword"] == "제주"


def test_refill_is_saved_to_queue(tmp_path, monkeypatch):
    setup(tmp_path, monkeypatch)
    monkeypatch.setattr(travel, "KEYWORDS", tmp_path / "k.json")
    travel.QUEUE.write_text("[]"); travel.DONE.write_text("[]"); travel.KEYWORDS.write_text('["제주"]')
    travel.prefetch(lambda kw: [{"name": "제주 패키지", "price": 1, "url": "https://x/products/7"}])
    q = json.loads(travel.QUEUE.read_text())
    assert q[0]["id"] == "coupang:7" and travel.next_item()["id"] == "coupang:7"


def test_prompts_include_rules_and_data(tmp_path, monkeypatch):
    setup(tmp_path, monkeypatch)
    travel.QUEUE.write_text(json.dumps([{"id": "coupang:9", "name": "부산 호텔", "price": 99000}], ensure_ascii=False))
    travel.DONE.write_text("[]")
    p = ready.prompt("travel")
    assert "부산 호텔" in p and '"item_id":"coupang:9"' in p and "프로필 링크에서 확인" in p
    p = ready.prompt("daily")  # 저장소의 최신 data/trends 를 읽는다
    assert "후킹" in p and "the main character" in p
