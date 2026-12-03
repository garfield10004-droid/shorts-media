from pipeline import shop


def test_add_prepends_and_dedupes(tmp_path):
    p = tmp_path / "shop.json"
    shop.add({"id": "coupang:1", "name": "A", "link": "https://x/1"}, p)
    shop.add({"id": "coupang:2", "name": "B", "link": "https://x/2"}, p)
    items = shop.add({"id": "coupang:1", "name": "A2", "link": "https://x/1"}, p)
    assert [i["id"] for i in items] == ["coupang:1", "coupang:2"] and items[0]["name"] == "A2"


def test_render_escapes_and_discloses(tmp_path):
    out = tmp_path / "index.html"
    shop.render([{"id": "1", "name": '<script>alert(1)</script>캐리어', "link": "https://link.coupang.com/a",
                  "partner": "coupang", "price": 39000, "video": "https://youtube.com/shorts/abc"}], out)
    html = out.read_text()
    assert "<script>alert(1)" not in html and "&lt;script&gt;" in html
    assert "쿠팡 파트너스" in html and 'rel="sponsored nofollow noopener"' in html
    assert "39,000원" in html and "영상 보기" in html


def test_render_naver_disclosure_and_empty(tmp_path):
    out = tmp_path / "i.html"
    shop.render([{"id": "n", "name": "N", "link": "https://naver.me/x", "partner": "naver"}], out)
    assert "네이버 쇼핑 커넥트" in out.read_text()
    shop.render([], out)
    assert "아직 등록된 상품이 없어요" in out.read_text()


def test_site_url(monkeypatch):
    monkeypatch.setenv("PUBLIC_SITE_BASE", "https://u.github.io/shorts-media/")
    assert shop.site_url() == "https://u.github.io/shorts-media/shop/"
