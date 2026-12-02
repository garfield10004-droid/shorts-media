import json
from pipeline import travel


def setup(tmp_path, monkeypatch, queue, done=()):
    monkeypatch.setattr(travel, "QUEUE", tmp_path / "q.json")
    monkeypatch.setattr(travel, "DONE", tmp_path / "d.json")
    monkeypatch.setattr(travel, "KEYWORDS", tmp_path / "k.json")
    travel.QUEUE.write_text(json.dumps(queue)); travel.DONE.write_text(json.dumps(list(done)))
    travel.KEYWORDS.write_text(json.dumps(["제주"]))


def test_next_skips_done(tmp_path, monkeypatch):
    setup(tmp_path, monkeypatch, [{"id": "a", "name": "A"}, {"id": "b", "name": "B"}], done=["a"])
    assert travel.next_item()["id"] == "b"


def test_refill_from_search_when_empty(tmp_path, monkeypatch):
    setup(tmp_path, monkeypatch, [])
    item = travel.next_item(lambda kw: [{"name": "제주 패키지", "price": 1, "url": "https://x/1"}])
    assert item["partner"] == "coupang" and item["link"] == "https://x/1"
    travel.mark_done(item)
    assert travel.next_item(lambda kw: [{"name": "제주 패키지", "price": 1, "url": "https://x/1"}]) is None


def test_none_when_nothing(tmp_path, monkeypatch):
    setup(tmp_path, monkeypatch, [])
    assert travel.next_item(lambda kw: []) is None


def test_stable_id_ignores_changing_trace_params(tmp_path, monkeypatch):
    a = "https://link.coupang.com/re/X?lptag=A&itemId=250598764&traceid=V0-1&requestid=111"
    b = "https://link.coupang.com/re/X?lptag=A&itemId=250598764&traceid=V0-2&requestid=222"
    assert travel.stable_id(a) == travel.stable_id(b) == "coupang:250598764"
    assert travel.stable_id(a, product_id=99) == "coupang:250598764"   # 링크 안 번호 우선(기록과 일치)
    assert travel.stable_id("https://link.coupang.com/a/xyz", product_id=99) == "coupang:99"
    setup(tmp_path, monkeypatch, [], done=["coupang:250598764"])
    assert travel.next_item(lambda kw: [{"name": "같은 상품", "url": b}]) is None
