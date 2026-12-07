import json
import pytest
from PIL import Image
from pipeline import product


def make_dir(root, pid="123", n=3, info=None, exts=None):
    d = root / pid; d.mkdir(parents=True)
    for i in range(n):
        ext = (exts or ["png"] * n)[i]
        Image.new("RGB", (400, 300), (i * 50, 80, 120)).save(d / f"{i:02d}.{ext}")
    if info is not False:
        (d / "info.json").write_text(json.dumps(info or {"name": "테스트 상품", "price": 12900, "link": "https://link.coupang.com/a/x"}))
    return d


def test_load_item_reads_info_and_sorted_images(tmp_path):
    make_dir(tmp_path, n=4, exts=["png", "jpg", "jpeg", "webp"])
    (tmp_path / "123" / "notes.txt").write_text("x")
    it = product.load_item("123", root=tmp_path)
    assert it["id"] == "product:123" and it["name"] == "테스트 상품" and it["partner"] == "coupang"
    assert [p.name for p in it["images"]] == ["00.png", "01.jpg", "02.jpeg", "03.webp"]


def test_load_item_caps_images_at_six(tmp_path):
    make_dir(tmp_path, n=8)
    assert len(product.load_item("123", root=tmp_path)["images"]) == product.MAX_IMAGES == 6


def test_load_item_no_images_raises_value_error(tmp_path):
    make_dir(tmp_path, n=0)
    with pytest.raises(ValueError):
        product.load_item("123", root=tmp_path)


def test_load_item_missing_price_and_link(tmp_path):
    make_dir(tmp_path, info={"name": "이름만"})
    it = product.load_item("123", root=tmp_path)
    assert it["price"] is None and it["link"] == ""


def test_load_item_missing_folder_or_name(tmp_path):
    with pytest.raises(FileNotFoundError):
        product.load_item("nope", root=tmp_path)
    make_dir(tmp_path, pid="9", info={"price": 1})
    with pytest.raises(ValueError):
        product.load_item("9", root=tmp_path)


def test_make_script_scene_count_and_title(tmp_path):
    make_dir(tmp_path, n=3)
    it = product.load_item("123", root=tmp_path)
    s = product.make_script(it)
    assert len(s["scenes"]) == len(it["images"]) + 2
    assert "테스트 상품" in s["title"] and len(s["title"]) <= 60
    assert "#쿠팡파트너스" in s["hashtags"]
    assert all(sc["narration"] and sc["caption"] for sc in s["scenes"])
