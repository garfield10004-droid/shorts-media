"""웹툰/만화 스타일 쇼츠 렌더러 — 실사 사진·실물 영상 없이 그림만 사용.

장면마다 AI 일러스트(웹툰 화풍) 1컷 → 굵은 테두리 컷 + 말풍선 + 내레이션 박스 + 의성어(효과음 글자)
→ 웹툰 스크롤 전환, 컷 안 줌/팬, 충격 장면은 집중선·흔들림 → TTS + BGM + 효과음.
그림 생성이 실패한 컷은 집중선 배경 + 큰 글자로 직접 그린 컷으로 대체(사진으로 넘어가지 않음).

scene 필드: narration(낭독), caption(내레이션 박스, [키워드]=빨간 강조), bubble(말풍선, 선택),
           sfx(의성어, 선택), image(영어 그림 설명), fx(zoom|pan|shake)
script 최상위: character(주인공 외형 영어 설명, 모든 컷에 동일하게 넣어 얼굴 일관성 유지), title

사용: python -m pipeline.comic data/comic_sample.json samples/comic_sample.mp4 [--no-tts]
"""
import json, math, os, pathlib, random, subprocess, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageEnhance

from pipeline.illust import W, H, FPS, ease_back
from pipeline.meme import tts, _dur, build_audio

# 화풍 지시는 프롬프트 맨 앞에 둬야 실사풍으로 새지 않는다
ART_HEAD = "flat vector cartoon illustration, webtoon comic panel"
ART_TAIL = ("chibi cartoon proportions, big expressive eyes, exaggerated comedic expression, thick black outlines, "
            "simple flat colors, sticker art style, NOT a photo, no text, no letters, no speech bubble, no watermark")
# 무료 모델은 만화 선화가 약해서 색 단순화 + 외곽선 필터로 그림 느낌을 확실히 낸다 (Gemini는 기본 끔)
TOON = os.getenv("COMIC_TOON", "auto")
FONT = "/usr/share/fonts/truetype/nanum/NanumSquareRoundB.ttf"
FONT_X = "/usr/share/fonts/truetype/nanum/NanumSquareB.ttf"
INK = (22, 18, 28)
PAPER = (250, 246, 236)
# 컷 위치(쇼츠 상단 UI·하단 버튼 영역을 피함)
PX0, PY0, PW, PH = 60, 250, 960, 1130
ZOOM_UP = 1.18  # 줌/팬 여유
SCROLL = 0.42   # 컷 전환(스크롤) 시간


def _f(size, path=FONT):
    return ImageFont.truetype(path, size)


def _wrap(d, text, font, maxw):
    out = []
    for para in text.split("\n"):
        cur = ""
        for word in para.split(" "):
            t = (cur + " " + word).strip()
            if d.textlength(t.replace("[", "").replace("]", ""), font=font) > maxw and cur:
                out.append(cur); cur = word
            else:
                cur = t
        out.append(cur)
    return out


# ───────────────────────── 그림 준비 ─────────────────────────
def illustrate(script, work, provider=None):
    """장면별 웹툰 일러스트 생성. 실패한 컷은 None(→ 직접 그린 컷으로 대체)."""
    from pipeline import imagegen
    char = script.get("character", "")
    seed = random.Random(script.get("title", "")).randint(1, 99999)  # 한 편 안에서는 같은 시드 → 화풍 일관
    out = []
    for i, s in enumerate(script["scenes"]):
        prompt = s.get("image") or s.get("visual") or s["caption"]
        who = f". main character: {char}" if char and "main character" in prompt.lower() else ""  # 사물 컷엔 사람 안 그림
        prompt = f"{ART_HEAD}. {prompt}{who}. {ART_TAIL}"
        try:
            out.append(imagegen.generate(prompt, pathlib.Path(work) / "art", w=832, h=1008, seed=seed,
                                         provider=provider, style=""))
            print(f"  그림 {i + 1}/{len(script['scenes'])} 완료")
        except Exception as e:
            print(f"  그림 {i + 1} 실패 → 직접 그린 컷 사용:", str(e)[:120])
            out.append(None)
    return out


def speed_lines(w, h, cx, cy, n=90, color=INK, seed=0, inner=0.28):
    """만화 집중선."""
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    r = random.Random(seed); R = math.hypot(w, h)
    for k in range(n):
        a = 2 * math.pi * k / n + r.uniform(-.03, .03)
        r0 = R * r.uniform(inner, inner + .18); wd = r.uniform(.006, .016)
        p = [(cx + math.cos(a) * R, cy + math.sin(a) * R), (cx + math.cos(a) * r0, cy + math.sin(a) * r0),
             (cx + math.cos(a + wd) * R, cy + math.sin(a + wd) * R)]
        d.polygon(p, fill=color + (255,))
    return im


def fallback_art(text, idx):
    """그림 생성 실패 시: 색 배경 + 집중선 + 큰 글자 컷(직접 그림)."""
    cols = [((255, 214, 90), (255, 140, 80)), ((140, 210, 255), (90, 120, 230)), ((255, 170, 200), (200, 110, 220)),
            ((170, 240, 190), (60, 180, 150))]
    a, b = cols[idx % len(cols)]
    w, h = int(PW * ZOOM_UP), int(PH * ZOOM_UP)
    g = np.linspace(0, 1, h)[:, None, None]
    im = Image.fromarray((np.array(a) * (1 - g) + np.array(b) * g).repeat(w, 1).astype(np.uint8)).convert("RGBA")
    im.alpha_composite(speed_lines(w, h, w / 2, h / 2, 70, (255, 255, 255), idx, .32))
    d = ImageDraw.Draw(im); f = _f(120, FONT_X)
    lines = _wrap(d, text.replace("[", "").replace("]", ""), f, w - 260)
    y = h / 2 - len(lines) * 75
    for ln in lines:
        d.text((w / 2, y), ln, font=f, fill="white", anchor="mt", stroke_width=12, stroke_fill=INK); y += 150
    return im.convert("RGB")


def toon(im, colors=14, edge=26):
    """사진 같은 질감 제거: 평활화 → 색 수 줄이기(셀 채색) → 색 경계에 검은 외곽선."""
    sm = im
    for _ in range(3):
        sm = sm.filter(ImageFilter.MedianFilter(5))
    q = ImageEnhance.Color(sm).enhance(1.35).quantize(colors, method=Image.Quantize.MEDIANCUT).convert("RGB")
    q = q.filter(ImageFilter.ModeFilter(5))
    L = np.asarray(q.convert("L"), np.float32)
    dx = np.abs(np.diff(L, axis=1, prepend=L[:, :1])); dy = np.abs(np.diff(L, axis=0, prepend=L[:1]))
    em = Image.fromarray((np.maximum(dx, dy) > edge).astype(np.uint8) * 255).filter(ImageFilter.MaxFilter(3))
    out = np.asarray(q).copy(); out[np.asarray(em) > 0] = INK
    return Image.fromarray(out)


def _use_toon():
    return TOON == "on" or (TOON == "auto" and os.getenv("IMAGE_PROVIDER", "pollinations") == "pollinations")


def prep_art(path, text, idx):
    if path is None:
        return fallback_art(text, idx)
    im = Image.open(path).convert("RGB")
    iw, ih = im.size
    im = im.crop((0, 0, iw, int(ih * 0.93)))  # 무료 제공자 하단 워터마크 여백 제거
    if _use_toon():
        im = toon(im)
    iw, ih = im.size
    s = max(PW * ZOOM_UP / iw, PH * ZOOM_UP / ih)
    im = im.resize((int(iw * s + .5), int(ih * s + .5)), Image.LANCZOS)
    return im if _use_toon() else ImageEnhance.Color(im).enhance(1.12)


# ───────────────────────── 만화 요소 ─────────────────────────
def paper_bg():
    """종이 질감 + 스크린톤 점."""
    bg = Image.new("RGB", (W, H), PAPER); d = ImageDraw.Draw(bg)
    for y in range(0, H, 26):
        for x in range((y // 26) % 2 * 13, W, 26):
            d.ellipse((x - 2.2, y - 2.2, x + 2.2, y + 2.2), fill=(236, 230, 214))
    return bg


def title_tag(title, ep):
    f = _f(46); d0 = ImageDraw.Draw(Image.new("RGB", (1, 1)))
    t = title if d0.textlength(title, font=f) < 780 else title[:22] + "…"
    w = int(d0.textlength(t, font=f)) + 70; ew = int(d0.textlength(ep, font=_f(38))) + 40
    im = Image.new("RGBA", (w + ew + 10, 90), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    d.rounded_rectangle((0, 8, ew, 82), 18, fill=(255, 80, 90), outline=INK, width=5)
    d.text((ew / 2, 45), ep, font=_f(38), fill="white", anchor="mm")
    d.rounded_rectangle((ew + 10, 8, ew + 10 + w - 1, 82), 18, fill="white", outline=INK, width=5)
    d.text((ew + 10 + w / 2, 45), t, font=f, fill=INK, anchor="mm")
    return im


def narration_box(text):
    """내레이션 박스(노란 사각형). [키워드]는 빨간 강조."""
    f = _f(66); d0 = ImageDraw.Draw(Image.new("RGB", (1, 1)))
    lines = _wrap(d0, text, f, 820)
    lw = max(d0.textlength(l.replace("[", "").replace("]", ""), font=f) for l in lines)
    w, h = int(lw) + 80, len(lines) * 88 + 50
    im = Image.new("RGBA", (w + 14, h + 14), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    d.rectangle((14, 14, w + 13, h + 13), fill=INK)  # 그림자
    d.rectangle((0, 0, w, h), fill=(255, 228, 92), outline=INK, width=6)
    hi = False
    for li, ln in enumerate(lines):
        x = (w - d.textlength(ln.replace("[", "").replace("]", ""), font=f)) / 2; y = 25 + li * 88
        for ch in ln:
            if ch in "[]": hi = ch == "["; continue
            d.text((x, y), ch, font=f, fill=(226, 40, 50) if hi else INK)
            x += d.textlength(ch, font=f)
    return im


def bubble(text, tail_right=False):
    """말풍선(타원 + 꼬리)."""
    f = _f(58); d0 = ImageDraw.Draw(Image.new("RGB", (1, 1)))
    lines = _wrap(d0, text, f, 520)
    lw = max(d0.textlength(l, font=f) for l in lines)
    bw, bh = int(lw * 1.32) + 90, int(len(lines) * 74 * 1.35) + 80
    im = Image.new("RGBA", (bw + 20, bh + 110), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    tx = bw * (0.70 if tail_right else 0.30)
    tail = [(tx - 40, bh - 30), (tx + 40, bh - 30), (tx + (70 if tail_right else -70), bh + 95)]
    for grow, col in ((6, INK), (0, "white")):
        d.ellipse((10 - grow, 10 - grow, bw + grow, bh + grow), fill=col)
        tp = [(x + (grow if i == 1 else -grow if i == 0 else 0), y + (grow * 2 if i == 2 else 0)) for i, (x, y) in enumerate(tail)]
        d.polygon(tp, fill=col)
    d.ellipse((10, 10, bw, bh), fill="white")
    y = (bh + 10 - len(lines) * 74) / 2
    for ln in lines:
        d.text(((bw + 10) / 2, y), ln, font=f, fill=INK, anchor="mt"); y += 74
    return im


def sfx_text(text, idx):
    """의성어(쾅!, 두둥 등): 굵은 글자 + 이중 테두리 + 기울임."""
    f = _f(170, FONT_X); d0 = ImageDraw.Draw(Image.new("RGB", (1, 1)))
    tw = int(d0.textlength(text, font=f)) + 120
    im = Image.new("RGBA", (tw, 280), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    fill = [(255, 70, 70), (255, 210, 40), (90, 200, 255), (255, 120, 200)][idx % 4]
    d.text((tw / 2, 140), text, font=f, fill="white", anchor="mm", stroke_width=26, stroke_fill="white")
    d.text((tw / 2, 140), text, font=f, fill=fill, anchor="mm", stroke_width=12, stroke_fill=INK)
    return im.rotate(10 if idx % 2 else -10, expand=True, resample=Image.BICUBIC)


# ───────────────────────── 컷 합성 ─────────────────────────
def panel_frame(art, fx, t, dur, rnd, lines=None):
    """컷 내부(줌/팬/흔들림) + 굵은 테두리. (PW+28, PH+28) RGBA 반환(그림자 포함)."""
    sw, sh = art.size; u = min(t / dur, 1)
    if fx == "pan":
        z, dx, dy = 1.04 + .04 * u, (u - .5) * .12, 0
    elif fx == "shake":
        k = max(0, 1 - t / .6); z = 1.08 + .05 * u + .08 * k
        dx, dy = rnd.uniform(-1, 1) * .025 * k, rnd.uniform(-1, 1) * .025 * k
    else:
        z, dx, dy = 1.0 + .10 * u + .06 * (1 - min(t / .3, 1)) ** 2, 0, 0
    vw, vh = sw / z, sh / z
    cx, cy = sw / 2 + dx * sw, sh / 2 + dy * sh
    x0 = min(max(cx - vw / 2, 0), sw - vw); y0 = min(max(cy - vh / 2, 0), sh - vh)
    inner = art.resize((PW, PH), Image.BILINEAR, box=(x0, y0, x0 + vw, y0 + vh)).convert("RGBA")
    if lines is not None:  # 충격 장면: 집중선이 잠깐 강하게
        a = 0.85 if t < .5 else max(.35, .85 - (t - .5))
        inner.alpha_composite(_fade(lines, a))
    out = Image.new("RGBA", (PW + 28, PH + 28), (0, 0, 0, 0)); d = ImageDraw.Draw(out)
    d.rectangle((18, 18, PW + 27, PH + 27), fill=INK)  # 그림자
    out.paste(inner, (0, 0))
    d.rectangle((0, 0, PW - 1, PH - 1), outline=INK, width=10)
    return out


_fade_cache = {}
def _fade(im, a):
    key = (id(im), round(a, 2))
    if key not in _fade_cache:
        c = im.copy(); c.putalpha(im.getchannel("A").point(lambda v: int(v * a))); _fade_cache[key] = c
    return _fade_cache[key]


def _pop(fr, img, xy, t, delay, dur=.28, anchor="mm"):
    u = min(max((t - delay) / dur, 0), 1)
    if u <= 0:
        return
    s = .5 + .5 * ease_back(u)
    im = img if s == 1 else img.resize((max(1, int(img.width * s)), max(1, int(img.height * s))), Image.BILINEAR)
    if u < .35:
        im = _fade(im, u / .35) if s != 1 else _fade(img, u / .35)
    x, y = xy
    if anchor == "mm":
        x, y = x - im.width // 2, y - im.height // 2
    elif anchor == "mb":
        x, y = x - im.width // 2, y - im.height
    fr.alpha_composite(im, (int(x), int(y)))


def ease_out(u): return 1 - (1 - u) ** 3


def build(script, out_path, work=None, use_tts=True, images=None, provider=None):
    work = pathlib.Path(work or pathlib.Path(out_path).with_suffix("")); work.mkdir(parents=True, exist_ok=True)
    sc = script["scenes"]
    if images is None:
        print("웹툰 그림 생성 중…")
        images = illustrate(script, work, provider)
    voices, durs = [], []
    for i, s in enumerate(sc):
        v = None
        if use_tts:
            try:
                v = work / f"v{i}.mp3"; tts(s["narration"], v)
            except Exception as e:
                print("TTS 사용 불가 → 무음 타이밍:", type(e).__name__); v = None; use_tts = False
        voices.append(v)
        durs.append(max(1.9, (_dur(v) + .45) if v else len(s["narration"]) * .17 + 1.0))
    starts = [sum(durs[:i]) for i in range(len(durs))]; total = sum(durs)
    wav = work / "mix.wav"
    build_audio(starts, durs, [s.get("fx", "zoom") for s in sc], voices, total, wav)

    arts = [prep_art(images[i], s["caption"], i) for i, s in enumerate(sc)]
    boxes = [narration_box(s["caption"]) for s in sc]
    bubs = [bubble(s["bubble"], tail_right=i % 2 == 1) if s.get("bubble") else None for i, s in enumerate(sc)]
    sfxs = [sfx_text(s["sfx"], i) if s.get("sfx") else None for i, s in enumerate(sc)]
    slines = [speed_lines(PW, PH, PW / 2, PH * .45, 110, INK, i) if s.get("fx") == "shake" else None
              for i, s in enumerate(sc)]
    bg = paper_bg().convert("RGBA")
    tag = title_tag(script.get("title", ""), script.get("ep", "EP"))
    bg.alpha_composite(tag, ((W - tag.width) // 2, 120))
    white = Image.new("RGBA", (W, H), (255, 255, 255, 255))
    rnd = random.Random(3)

    ff = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                           "-r", str(FPS), "-i", "-", "-i", str(wav), "-c:v", "libx264", "-preset", "medium", "-crf", "22",
                           "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", "-shortest",
                           str(out_path)], stdin=subprocess.PIPE)

    def overlays(fr, i, t, oy):
        t = t - (SCROLL if i > 0 else 0)  # 스크롤이 끝난 뒤 말풍선·글자가 튀어나오게
        b = bubs[i]
        if b is not None:  # 말풍선: 컷 상단, 좌우 번갈아
            bx = PX0 + 40 + b.width // 2 if i % 2 == 0 else PX0 + PW - 40 - b.width // 2
            _pop(fr, b, (bx, PY0 + 40 + b.height // 2 + oy), t, .35)
        s = sfxs[i]
        if s is not None:  # 의성어: 말풍선 반대편
            sx = PX0 + PW - s.width // 2 + 10 if i % 2 == 0 else PX0 + s.width // 2 - 10
            sy = PY0 + PH * (.42 if b is not None else .2) + oy
            _pop(fr, s, (sx, sy), t, .08, .22)
        _pop(fr, boxes[i], (W // 2, PY0 + PH + 120 + oy), t, .18, anchor="mb")

    for n in range(int(total * FPS)):
        T = n / FPS
        i = max(k for k, s0 in enumerate(starts) if s0 <= T + 1e-9)
        t = T - starts[i]; fx = sc[i].get("fx", "zoom")
        fr = bg.copy()
        if i > 0 and t < SCROLL:  # 웹툰처럼 아래에서 위로 스크롤
            u = ease_out(t / SCROLL); off = int((1 - u) * (H - PY0 + 40))
            pt = i - 1; pT = T - starts[pt]
            fr.alpha_composite(panel_frame(arts[pt], sc[pt].get("fx", "zoom"), pT, durs[pt], rnd, slines[pt]),
                               (PX0, PY0 + off - (H - PY0 + 40)))
            overlays(fr, pt, pT, off - (H - PY0 + 40))
            fr.alpha_composite(panel_frame(arts[i], fx, t, durs[i], rnd, slines[i]), (PX0, PY0 + off))
        else:
            fr.alpha_composite(panel_frame(arts[i], fx, t, durs[i], rnd, slines[i]), (PX0, PY0))
            overlays(fr, i, t, 0)
        if fx == "shake" and t < .12:  # 충격 플래시
            fr = Image.blend(fr, white, .6 * (1 - t / .12))
        ff.stdin.write(fr.convert("RGB").tobytes())
    ff.stdin.close(); ff.wait()
    return out_path


if __name__ == "__main__":
    s = json.load(open(sys.argv[1]))
    print(build(s, sys.argv[2], use_tts="--no-tts" not in sys.argv))
