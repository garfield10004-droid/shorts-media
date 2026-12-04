from pipeline import hookscore as h, script


def test_strong_hook_beats_greeting():
    strong = h.score("이 여행템 하나 안 챙겨서 3만원 날렸어요")
    weak = h.score("안녕하세요 여러분 오늘은 여행 준비물을 알아보겠습니다")
    assert strong["overall"] > weak["overall"]
    assert weak["verdict"] == "WEAK" and weak["flags"]


def test_empty_and_rank_order():
    assert h.score("")["overall"] >= 0
    rows = h.rank([{"scenes": [{"narration": "오늘은 소개해 드릴게요"}]},
                   {"scenes": [{"narration": "제주 숙소 3곳, 절대 여기만은 피하세요"}]}])
    assert rows[0][0] >= rows[1][0] and "절대" in rows[0][2]
    assert "점" in h.hints([{"scenes": [{"narration": "테스트"}]}])


def test_script_generation_records_hook_score(monkeypatch):
    good = {"topic": "t", "title": "t", "scenes": [{"narration": "이거 안 챙기면 3만원 날려요"}] * 5,
            "product_keyword": "k", "hashtags": []}
    calls = []

    def fake(prompt, **kw):
        calls.append(prompt)
        return {"candidates": [good, good, good]} if len(calls) == 1 else dict(good)
    monkeypatch.setattr(script, "_ask", fake)
    out = script.generate_from_template({"life_angle": "x"}, 1)
    assert out["hook_score"]["overall"] > 0 and "훅 점수" in calls[1]
