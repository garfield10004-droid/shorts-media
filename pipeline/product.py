"""상품 사진 슬라이드 쇼츠: products/<상품ID>/ 의 사진 + info.json → 세로 영상.
쿠팡 페이지에는 접속하지 않는다(사진은 사용자가 저장해 둔 것만 사용)."""
import json, pathlib
from PIL import Image, ImageDraw, ImageFilter
from pipeline import render
from pipeline.render import W, H

DISCLOSURE = "이 영상은 쿠팡 파트너스 활동의 일환으로, 이에 따른 일정액의 수수료를 제공받습니다."

MAX_IMAGES = 6
CUTOUT_MODEL = "isnet-general-use"  # 라이선스가 느슨한 모델(rembg 기본값 bria 는 비상업용이라 쓰지 않는다)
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
            "link": info.get("link") or "", "partner": info.get("partner", "coupang"), "images": imgs,
            "cutout": bool(info.get("cutout")), "cutout_model": info.get("cutout_model") or CUTOUT_MODEL}


def _won(price):
    return f"{int(price):,}원"


def make_script(item):
    name, price, n = item["name"], item.get("price"), len(item["images"])
    mid = ["사진으로 먼저 확인해 보세요", "이 각도에서 한번 보세요", "다른 모습도 볼까요",
           "색감은 이렇게 보여요", "이쪽에서도 보세요", "한 장 더 보세요"]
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


def _wrap_words(d, text, font, maxw):
    """띄어쓰기 단위로 줄바꿈(한 글자만 다음 줄로 넘어가는 일 방지). 한 단어가 한 줄보다 길 때만 글자 단위."""
    lines, cur = [], ""
    for w in text.split():
        trial = f"{cur} {w}".strip()
        if d.textlength(trial, font=font) <= maxw:
            cur = trial
            continue
        if cur:
            lines.append(cur); cur = ""
        if d.textlength(w, font=font) <= maxw:
            cur = w
            continue
        for ch in w:
            if cur and d.textlength(cur + ch, font=font) > maxw:
                lines.append(cur); cur = ch
            else:
                cur += ch
    return lines + ([cur] if cur else [])


def cutout_image(path, model=CUTOUT_MODEL):
    """rembg 로 사진 배경을 지운 RGBA PNG 를 `_cutout/<모델>/` 에 만들어 두고(있으면 재사용) 그 경로를 돌려준다.
    모델은 항상 명시한다: rembg 기본 모델은 상업적 이용에 제한이 있어 수익용 영상에 쓰면 안 된다."""
    path = pathlib.Path(path)
    out = path.parent / "_cutout" / model / f"{path.stem}.png"
    if out.exists():
        return out
    try:
        from rembg import new_session, remove
    except ImportError as e:
        raise RuntimeError('배경 제거에는 rembg 가 필요합니다: pip install "rembg[cpu]"') from e
    out.parent.mkdir(parents=True, exist_ok=True)
    remove(Image.open(path).convert("RGB"), session=new_session(model)).save(out)
    return out


def _clean_background():
    """배경이 지워진 사진 아래에 까는 밝은 세로 그라데이션."""
    top, bot = (250, 250, 252), (222, 226, 236)
    col = Image.new("RGB", (1, H))
    col.putdata([tuple(int(top[i] + (bot[i] - top[i]) * y / (H - 1)) for i in range(3)) for y in range(H)])
    return col.resize((W, H))


def _photo_layer(image_path):
    """줌이 걸리는 레이어(글자 없음). 투명 영역이 있는 사진(배경 제거본)은 깨끗한 그라데이션 위에,
    그렇지 않으면 같은 사진을 키워 흐리게 만든 배경 위에 가로 맞춤으로 얹는다."""
    raw = Image.open(image_path)
    cut = raw.mode in ("RGBA", "LA") and raw.getchannel("A").getextrema()[0] < 255
    src = raw.convert("RGBA" if cut else "RGB")
    if cut:
        bg = _clean_background()
    else:
        bg = src.resize((W, H), Image.LANCZOS).filter(ImageFilter.GaussianBlur(40))
        bg = Image.blend(bg, Image.new("RGB", (W, H), (0, 0, 0)), 0.35)
    fg_h = min(int(src.height * W / src.width), 1300)
    fg = src.resize((int(src.width * fg_h / src.height), fg_h), Image.LANCZOS) if src.width * fg_h / src.height <= W \
        else src.resize((W, int(src.height * W / src.width)), Image.LANCZOS)
    pos = ((W - fg.width) // 2, 330 + (1300 - fg.height) // 2)
    bg.paste(fg, pos, fg if cut else None)
    return bg


def _band(y0, y1):
    """글자 뒤에 까는 반투명 어두운 띠(밝은 배경에서도 대가성 문구가 읽히게)."""
    band = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(band).rounded_rectangle((30, y0, W - 30, y1), 24, fill=(0, 0, 0, 150))
    return band


def _text_layer(caption, price=None):
    """투명 글자 레이어: 자막(최대 2줄) + 가격 + 하단 대가성 문구. 줌 없이 고정."""
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(img)
    font = render._font(84)
    lines = _wrap_words(d, caption, font, W - 140)
    if len(lines) > 2:
        lines = lines[:2]
        while lines[1] and d.textlength(lines[1] + "…", font=font) > W - 140:
            lines[1] = lines[1][:-1]
        lines[1] = lines[1].rstrip() + "…"
    y = 90
    for ln in lines:
        _outlined(d, ((W - d.textlength(ln, font=font)) / 2, y), ln, font, (255, 255, 255, 255)); y += 110
    if price:
        pf = render._font(72)
        _outlined(d, ((W - d.textlength(price, font=pf)) / 2, 1700), price, pf, (255, 226, 0, 255))
    df = render._font(34)
    img.alpha_composite(_band(1795, 1900))
    d = ImageDraw.Draw(img)
    for i, ln in enumerate(_wrap_words(d, DISCLOSURE, df, W - 120)):
        _outlined(d, ((W - d.textlength(ln, font=df)) / 2, 1810 + i * 44), ln, df, (255, 255, 255, 255))
    return img


def frame_png(image_path, caption, path, price=None):
    """1080x1920 한 장(사진 + 글자). 영상은 두 레이어를 따로 만들어 글자만 고정한다."""
    bg = _photo_layer(image_path).convert("RGBA")
    bg.alpha_composite(_text_layer(caption, price))
    bg.convert("RGB").save(path)


def build(item, script, out_path, silent=False):
    import asyncio
    work = pathlib.Path(out_path).with_suffix(""); work.mkdir(parents=True, exist_ok=True)
    imgs, n = item["images"], len(script["scenes"])
    clips = []
    for i, sc in enumerate(script["scenes"]):
        img = imgs[0] if i == n - 1 else imgs[min(max(i - 1, 0), len(imgs) - 1)]
        if item.get("cutout"):
            img = cutout_image(img, item.get("cutout_model") or CUTOUT_MODEL)
        photo, txt, aud, clip = work / f"{i}.png", work / f"{i}_t.png", work / f"{i}.mp3", work / f"{i}.mp4"
        _photo_layer(img).save(photo)
        _text_layer(sc["caption"], _won(item["price"]) if item.get("price") and 0 < i < n - 1 else None).save(txt)
        if silent:
            render._run("-f", "lavfi", "-i", "anullsrc=r=24000:cl=mono", "-t", 3, aud)
        else:
            asyncio.run(render._tts(sc["narration"], aud))
        d = max(render._dur(aud) + 0.4, 2.5)
        frames = int(d * 30)
        render._run("-loop", 1, "-i", photo, "-loop", 1, "-i", txt, "-i", aud, "-t", d,
                    "-filter_complex",
                    f"[0:v]zoompan=z='1+0.0005*on':d={frames}:s={W}x{H}:fps=30[z];"
                    f"[z][1:v]overlay=0:0,format=yuv420p[o]",
                    "-map", "[o]", "-map", "2:a", "-shortest",
                    "-c:v", "libx264", "-preset", "veryfast", "-r", 30, "-video_track_timescale", 15360,
                    "-c:a", "aac", "-ar", 44100, "-ac", 2, clip)
        clips.append(clip)
    lst = work / "list.txt"
    lst.write_text("".join(f"file '{c.resolve()}'\n" for c in clips), encoding="utf-8")
    render._run("-f", "concat", "-safe", 0, "-i", lst, "-c", "copy", "-movflags", "+faststart", out_path)
    return out_path
