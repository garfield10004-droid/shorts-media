from pipeline import blog


def test_sanitize_removes_scripts_and_images():
    raw = '<h2>제목</h2><p>본문</p><script>alert(1)</script><img src="x" onerror="y"><a href="http://z">링크</a>'
    out = blog.sanitize(raw)
    assert "<script" not in out and "alert" not in out and "<img" not in out and "<a " not in out
    assert "<h2>제목</h2><p>본문</p>" in out


def test_is_duplicate_ignores_spacing_and_case():
    assert blog.is_duplicate("Seoul Subway  Guide!", ["seoul subway guide"])
    assert not blog.is_duplicate("부산 1일 코스", ["서울 1일 코스"])


def test_write_post_rejects_short_body():
    import pytest
    with pytest.raises(AssertionError):
        blog.write_post([], lambda p: {"title": "t", "html": "<p>짧음</p>", "labels": []})


def test_write_post_ok_and_sanitized():
    body = "<h2>소제목</h2><p>" + "가" * 700 + "</p><script>x</script>"
    post = blog.write_post(["a"], lambda p: {"title": "새 글", "html": body, "labels": ["여행"]})
    assert "<script" not in post["html"] and post["title"] == "새 글"


def test_check_reports_google_reason():
    import pytest

    class R:
        status_code = 403
        text = ""
        def json(self):
            return {"error": {"status": "PERMISSION_DENIED", "message": "no access", "errors": [{"reason": "forbidden"}]}}
    with pytest.raises(RuntimeError) as e:
        blog.check(R(), "글 목록 조회")
    assert "PERMISSION_DENIED" in str(e.value) and "forbidden" in str(e.value)
