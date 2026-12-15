from autolist import collect, registry

COUPANG = """<html><head>
<meta property="og:title" content="아누아 어성초 77 수딩 토너 250ml - 쿠팡!">
<meta property="og:image" content="//thumbnail.coupangcdn.com/thumbnails/remote/492x492ex/image/a.jpg">
<script type="application/ld+json">{"@type":"Product","name":"아누아 어성초 77 수딩 토너 250ml",
 "brand":{"name":"아누아"},"offers":{"price":"19900"},"image":["https://img/b.jpg"]}</script>
</head><body></body></html>"""


def test_parse_coupang_page():
    info = collect.parse_product("https://www.coupang.com/vp/products/1", COUPANG)
    assert info["name"] == "아누아 어성초 77 수딩 토너 250ml"
    assert info["price"] == 19900
    assert info["source"] == "쿠팡" and info["images"]
    p = collect.to_product(info, "K001", {"화장품": 300}, {"qoo10": True, "shopee": True})
    assert p.sku == "K001" and p.domestic_ship == 0 and p.source_url.endswith("/1")


def test_registry_sources_and_currency():
    assert registry.source_of("https://smartstore.naver.com/x/products/1") == "네이버"
    assert registry.source_of("https://www.coupang.com/vp/products/1") == "쿠팡"
    assert registry.to_krw(10, "KRW") == 10
    assert registry.to_krw(10, "CNY", {"CNY": 190}) == 1900
