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
    assert "#쿠팡파트너스" in s["hashtags"] and s["kind"] == "product"
    assert all(sc["narration"] and sc["caption"] for sc in s["scenes"])


import shutil, subprocess


@pytest.mark.parametrize("size,mode", [((800, 400), "RGB"), ((300, 900), "RGB"), ((500, 500), "RGBA")])
def test_frame_png_size_for_wide_tall_and_rgba_images(tmp_path, size, mode):
    src = tmp_path / "a.png"; Image.new(mode, size, (200, 50, 50, 128) if mode == "RGBA" else (200, 50, 50)).save(src)
    out = tmp_path / "f.png"
    product.frame_png(src, "캡션", out, price="12,900원")
    assert Image.open(out).size == (1080, 1920)


def test_frame_png_long_name_does_not_overflow(tmp_path):
    src = tmp_path / "a.png"; Image.new("RGB", (400, 400), "blue").save(src)
    product.frame_png(src, "아주 긴 상품 이름 " * 20, tmp_path / "f.png")
    assert (tmp_path / "f.png").exists()


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg 없음")
def test_build_silent_makes_1080x1920_video(tmp_path):
    make_dir(tmp_path, n=3)
    it = product.load_item("123", root=tmp_path)
    out = product.build(it, product.make_script(it), tmp_path / "o.mp4", silent=True)
    r = subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "stream=width,height:format=duration",
                                 "-of", "json", str(out)])
    j = json.loads(r)
    v = [s for s in j["streams"] if "width" in s][0]
    assert (v["width"], v["height"]) == (1080, 1920) and 8 <= float(j["format"]["duration"]) <= 40


import os, sys, pathlib

REPO = pathlib.Path(__file__).resolve().parent.parent


def run_cli(cwd, *args):
    env = {**os.environ, "PYTHONPATH": str(REPO)}
    return subprocess.run([sys.executable, str(REPO / "run.py"), *args], cwd=cwd, env=env,
                          capture_output=True, text=True)


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg 없음")
def test_run_product_dry_prints_description_and_disclosure(tmp_path):
    make_dir(tmp_path / "products", n=2)
    r = run_cli(tmp_path, "--product", "123", "--dry")
    assert r.returncode == 0, r.stderr[-800:]
    assert "테스트 상품" in r.stdout and "쿠팡 파트너스 활동" in r.stdout
    assert list((tmp_path / "out").glob("*.mp4"))


def test_run_product_without_images_exits_1(tmp_path):
    make_dir(tmp_path / "products", n=0)
    r = run_cli(tmp_path, "--product", "123", "--dry")
    assert r.returncode == 1 and "::error::" in r.stdout


def test_load_item_reads_korean_info_under_non_utf8_locale(tmp_path):
    """Windows(cp949)처럼 기본 인코딩이 UTF-8이 아니어도 한글 info.json 을 읽는다."""
    d = tmp_path / "products" / "1"; d.mkdir(parents=True)
    Image.new("RGB", (50, 50)).save(d / "01.jpg")
    (d / "info.json").write_text(json.dumps({"name": "한글 상품명", "price": 1000}, ensure_ascii=False),
                                 encoding="utf-8")
    code = ("import sys; sys.path.insert(0, %r); from pipeline import product; "
            "print(product.load_item('1', root=%r)['name'])" % (str(REPO), str(tmp_path / "products")))
    env = {**os.environ, "LC_ALL": "C", "PYTHONUTF8": "0", "PYTHONCOERCECLOCALE": "0", "PYTHONIOENCODING": "utf-8"}
    r = subprocess.run([sys.executable, "-X", "utf8=0", "-c", code], env=env, capture_output=True, text=True,
                       encoding="utf-8")
    assert r.returncode == 0, r.stderr[-500:]
    assert "한글 상품명" in r.stdout


def test_font_falls_back_to_windows_malgun(monkeypatch):
    """Linux 글꼴이 없고 Windows 맑은 고딕이 있으면 그 글꼴(크기 지정 가능)을 쓴다."""
    from pipeline import render
    seen = []

    def fake_glob(pat, recursive=False):
        return ["C:/Windows/Fonts/malgunbd.ttf"] if "malgunbd" in pat else []

    monkeypatch.setattr(render.glob, "glob", fake_glob)
    monkeypatch.setattr(render.ImageFont, "truetype", lambda path, size=None, **kw: seen.append((path, size)) or "FONT")
    assert render._font(80) == "FONT" and seen == [("C:/Windows/Fonts/malgunbd.ttf", 80)]
