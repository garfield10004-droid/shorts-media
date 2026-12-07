"""상품 사진 슬라이드 쇼츠: products/<상품ID>/ 의 사진 + info.json → 세로 영상.
쿠팡 페이지에는 접속하지 않는다(사진은 사용자가 저장해 둔 것만 사용)."""
import json, pathlib
from PIL import Image, ImageDraw, ImageFilter
from pipeline import render
from pipeline.render import W, H

DISCLOSURE = "이 영상은 쿠팡 파트너스 활동의 일환으로, 이에 따른 일정액의 수수료를 제공받습니다."

MAX_IMAGES = 6
EXTS = {".png", ".jpg", ".jpeg", ".webp"}


def load_item(pid, root="products"):
    d = pathlib.Path(root) / str(pid)
    if not d.is_dir():
        raise FileNotFoundError(f"상품 폴더가 없습니다: {d}")
    info_p = d / "info.json"
    if not info_p.exists():
        raise FileNotFoundError(f"info.json 이 없습니다: {info_p}")
    info = json.loads(info_p.read_text(encoding="utf-8"))
    if not info.get("name"):
        raise ValueError(f"{info_p} 에 name 이 없습니다")
    imgs = sorted(p for p in d.iterdir() if p.suffix.lower() in EXTS)[:MAX_IMAGES]
    if not imgs:
        raise ValueError(f"사진이 없습니다: {d} (png/jpg/jpeg/webp)")
    return {"id": f"product:{pid}", "name": info["name"], "price": info.get("price"),
            "link": info.get("link") or "", "partner": info.get("partner", "coupang"), "images": imgs}


def _won(price):
    return f"{int(price):,}원"


def make_script(item):
    name, price, n = item["name"], item.get("price"), len(item["images"])
    mid = ["이 각도에서 한번 보세요", "디테일을 가까이서 볼까요", "이렇게 쓰는 분들이 많아요",
           "구성은 이렇게 들어 있어요", "색감과 마감도 확인해 보세요", "실물 느낌 그대로예요"]
    scenes = [{"narration": f"오늘 소개할 상품, {name}입니다.", "caption": name}]
    for i in range(n):
        line = mid[i % len(mid)]
        cap = line
        if i == 0 and price:
            line = f"가격은 {_won(price)}이에요. {line}"; cap = _won(price)
        scenes.append({"narration": line, "caption": cap})
    scenes.append({"narration": "자세한 정보와 구매는 설명란 링크에서 확인하세요.", "caption": "설명란 링크 확인"})
    title = (f"{name} 한눈에 보기")[:60]
    return {"kind": "product", "title": title, "hashtags": ["#쿠팡파트너스", "#추천템", "#쇼핑"], "scenes": scenes}


def _outlined(d, xy, text, font, fill):
    d.text(xy, text, font=font, fill=fill, stroke_width=max(2, font.size // 10), stroke_fill=(0, 0, 0))


def frame_png(image_path, caption, path, price=None):
    """1080x1920: 흐린 확대 배경 + 가로 맞춤 전경 + 자막(최대 2줄) + 하단 대가성 문구."""
    src = Image.open(image_path).convert("RGB")
    bg = src.resize((W, H), Image.LANCZOS).filter(ImageFilter.GaussianBlur(40))
    bg = Image.blend(bg, Image.new("RGB", (W, H), (0, 0, 0)), 0.35)
    fg_h = min(int(src.height * W / src.width), 1300)
    fg = src.resize((int(src.width * fg_h / src.height), fg_h), Image.LANCZOS) if src.width * fg_h / src.height <= W \
        else src.resize((W, int(src.height * W / src.width)), Image.LANCZOS)
    bg.paste(fg, ((W - fg.width) // 2, 330 + (1300 - fg.height) // 2))
    d = ImageDraw.Draw(bg)
    font = render._font(84)
    lines = render._wrap(d, caption, font, W - 140)
    if len(lines) > 2:
        lines = lines[:2]; lines[1] = lines[1][:-1] + "…"
    y = 90
    for ln in lines:
        _outlined(d, ((W - d.textlength(ln, font=font)) / 2, y), ln, font, (255, 255, 255)); y += 110
    if price:
        pf = render._font(72); t = price
        _outlined(d, ((W - d.textlength(t, font=pf)) / 2, 1700), t, pf, (255, 226, 0))
    df = render._font(34)
    for i, ln in enumerate(render._wrap(d, DISCLOSURE, df, W - 120)):
        _outlined(d, ((W - d.textlength(ln, font=df)) / 2, 1810 + i * 44), ln, df, (255, 255, 255))
    bg.save(path)


def build(item, script, out_path, silent=False):
    import asyncio
    work = pathlib.Path(out_path).with_suffix(""); work.mkdir(parents=True, exist_ok=True)
    imgs, n = item["images"], len(script["scenes"])
    clips = []
    for i, sc in enumerate(script["scenes"]):
        img = imgs[min(max(i - 1, 0), len(imgs) - 1)]
        png, aud, clip = work / f"{i}.png", work / f"{i}.mp3", work / f"{i}.mp4"
        frame_png(img, sc["caption"], png, price=_won(item["price"]) if item.get("price") and 0 < i < n - 1 else None)
        if silent:
            render._run("-f", "lavfi", "-i", "anullsrc=r=24000:cl=mono", "-t", 3, aud)
        else:
            asyncio.run(render._tts(sc["narration"], aud))
        d = max(render._dur(aud) + 0.4, 2.5)
        frames = int(d * 30)
        render._run("-loop", 1, "-i", png, "-i", aud, "-t", d, "-shortest",
                    "-vf", f"zoompan=z='1+0.0005*on':d={frames}:s={W}x{H}:fps=30,format=yuv420p",
                    "-c:v", "libx264", "-preset", "veryfast", "-r", 30, "-video_track_timescale", 15360,
                    "-c:a", "aac", "-ar", 44100, "-ac", 2, clip)
        clips.append(clip)
    lst = work / "list.txt"
    lst.write_text("".join(f"file '{c.resolve()}'\n" for c in clips), encoding="utf-8")
    render._run("-f", "concat", "-safe", 0, "-i", lst, "-c", "copy", "-movflags", "+faststart", out_path)
    return out_path
