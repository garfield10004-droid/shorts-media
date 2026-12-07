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


def test_wrap_words_breaks_at_spaces_without_orphan_char():
    from PIL import ImageDraw
    from pipeline import render
    d = ImageDraw.Draw(Image.new("RGB", (10, 10)))
    font = render._font(84)
    text = "이 각도에서 한번 볼까요"
    full = d.textlength(text, font=font)
    lines = product._wrap_words(d, text, font, full * 0.7)
    assert len(lines) >= 2
    assert all(len(ln.replace(" ", "")) > 1 for ln in lines)
    assert " ".join(lines) == text


def test_script_has_no_unsupported_claims(tmp_path):
    make_dir(tmp_path, n=6)
    s = product.make_script(product.load_item("123", root=tmp_path))
    text = " ".join(sc["narration"] + sc["caption"] for sc in s["scenes"])
    for bad in ("분들이 많아요", "구성은", "실물 느낌", "후기", "인기", "베스트"):
        assert bad not in text


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg 없음")
def test_disclosure_text_stays_fixed_while_photo_zooms(tmp_path):
    d = tmp_path / "products" / "9"; d.mkdir(parents=True)
    Image.new("RGB", (900, 700), (30, 30, 30)).save(d / "01.jpg")
    (d / "info.json").write_text(json.dumps({"name": "상품", "price": 1000}), encoding="utf-8")
    it = product.load_item("9", root=tmp_path / "products")
    out = product.build(it, product.make_script(it), tmp_path / "o.mp4", silent=True)

    def white_in_band(t):
        png = tmp_path / f"t{t}.png"
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", str(t), "-i", str(out), "-frames:v", "1",
                        str(png)], check=True)
        band = Image.open(png).convert("RGB").crop((0, 1800, 1080, 1910))
        return sum(1 for p in band.getdata() if min(p) > 200)

    first, last = white_in_band(0.1), white_in_band(2.8)
    assert first > 500
    assert abs(first - last) <= first * 0.15


def test_load_item_reads_cutout_flag(tmp_path):
    make_dir(tmp_path, info={"name": "누끼 상품", "cutout": True})
    assert product.load_item("123", root=tmp_path)["cutout"] is True
    make_dir(tmp_path, pid="124", info={"name": "일반 상품"})
    assert product.load_item("124", root=tmp_path)["cutout"] is False


def test_photo_layer_transparent_png_uses_clean_background(tmp_path):
    """배경 제거된(투명) 사진은 흐린 사진 배경이 아니라 단색/그라데이션 배경 위에 얹는다."""
    src = tmp_path / "c.png"
    im = Image.new("RGBA", (600, 600), (0, 0, 0, 0))
    im.paste(Image.new("RGBA", (300, 300), (200, 30, 30, 255)), (150, 150))
    im.save(src)
    layer = product._photo_layer(src)
    assert layer.size == (1080, 1920)
    assert layer.getpixel((5, 5)) == layer.getpixel((1070, 5))      # 모서리는 같은 깨끗한 배경
    assert sum(layer.getpixel((5, 5))[:3]) > 600                    # 검정이 아닌 밝은 배경
    cx, cy = 540, 330 + 650
    assert layer.getpixel((cx, cy))[0] > 150 and layer.getpixel((cx, cy))[1] < 90   # 한가운데는 신발(빨강)


def test_cutout_image_uses_permissive_model_once_and_caches(tmp_path, monkeypatch):
    import sys, types
    calls, sessions = [], []
    fake = types.ModuleType("rembg")
    fake.new_session = lambda name: sessions.append(name) or f"session:{name}"
    fake.remove = lambda img, session=None: calls.append(session) or Image.new("RGBA", img.size, (1, 2, 3, 255))
    monkeypatch.setitem(sys.modules, "rembg", fake)
    src = tmp_path / "01.jpg"; Image.new("RGB", (40, 40), "white").save(src)
    out1 = product.cutout_image(src)
    out2 = product.cutout_image(src)
    assert out1 == out2 == tmp_path / "_cutout" / "isnet-general-use" / "01.png" and out1.exists()
    assert sessions == ["isnet-general-use"] and calls == ["session:isnet-general-use"]   # 비상업 모델(bria)을 쓰지 않는다
    assert Image.open(out1).mode == "RGBA"
    product.cutout_image(src, model="u2net")                                         # 모델을 바꾸면 따로 만든다
    assert sessions[-1] == "u2net" and (tmp_path / "_cutout" / "u2net" / "01.png").exists()


def test_cutout_image_without_rembg_explains_install(tmp_path, monkeypatch):
    import sys
    monkeypatch.setitem(sys.modules, "rembg", None)   # import 실패
    src = tmp_path / "01.jpg"; Image.new("RGB", (40, 40), "white").save(src)
    with pytest.raises(RuntimeError, match="pip install"):
        product.cutout_image(src)


def test_load_item_ignores_cutout_and_excluded_subfolders(tmp_path):
    d = make_dir(tmp_path, n=2)
    (d / "_cutout").mkdir(); Image.new("RGBA", (10, 10)).save(d / "_cutout" / "00.png")
    (d / "_excluded").mkdir(); Image.new("RGB", (10, 10)).save(d / "_excluded" / "99.png")
    assert len(product.load_item("123", root=tmp_path)["images"]) == 2


def test_load_item_reads_cutout_model(tmp_path):
    make_dir(tmp_path, info={"name": "x", "cutout": True, "cutout_model": "u2net"})
    assert product.load_item("123", root=tmp_path)["cutout_model"] == "u2net"
    make_dir(tmp_path, pid="124", info={"name": "y", "cutout": True})
    assert product.load_item("124", root=tmp_path)["cutout_model"] == product.CUTOUT_MODEL == "isnet-general-use"


def test_disclosure_has_dark_band_for_readability_on_light_background():
    layer = product._text_layer("캡션")
    assert layer.getpixel((60, 1800))[3] >= 100       # 하단 문구 뒤 반투명 어두운 띠
