"""장면별 이미지(자막 카드) + TTS 음성 → 1080x1920 세로 영상."""
import asyncio, glob, pathlib, random, subprocess
from PIL import Image, ImageDraw, ImageFont
from pipeline import pexels

W, H = 1080, 1920
VOICE = "ko-KR-SunHiNeural"
PALETTES = [((255, 110, 90), (90, 40, 140)), ((40, 120, 255), (20, 20, 80)),
            ((255, 190, 60), (190, 60, 80)), ((40, 200, 150), (10, 70, 90)),
            ((250, 90, 160), (60, 30, 120))]


def _font(size):
    for pat in ("/usr/share/fonts/**/Nanum*Bold*.ttf", "/usr/share/fonts/**/NotoSansCJK*Bold*",
                "/usr/share/fonts/**/NanumGothic*.ttf", "/usr/share/fonts/**/wqy-zenhei.ttc",
                "C:/Windows/Fonts/malgunbd.ttf", "C:/Windows/Fonts/malgun.ttf"):  # Windows 맑은 고딕
        f = glob.glob(pat, recursive=True)
        if f:
            return ImageFont.truetype(f[0], size)
    return ImageFont.load_default()


def _wrap(draw, text, font, maxw):
    lines, cur = [], ""
    for ch in text:
        if draw.textlength(cur + ch, font=font) > maxw and cur:
            lines.append(cur); cur = ch
        else:
            cur += ch
    return lines + [cur]


def card(text, idx, path, total):
    top, bot = PALETTES[idx % len(PALETTES)] if idx else random.choice(PALETTES)
    img = Image.new("RGB", (W, H)); px = img.load()
    for y in range(H):
        t = y / H
        c = tuple(int(top[i] * (1 - t) + bot[i] * t) for i in range(3))
        for x in range(0, W, 1):
            px[x, y] = c
    d = ImageDraw.Draw(img)
    font = _font(104)
    lines = _wrap(d, text, font, W - 160)
    lh = 140; y0 = (H - lh * len(lines)) // 2
    for i, ln in enumerate(lines):
        w = d.textlength(ln, font=font)
        d.text(((W - w) / 2, y0 + i * lh), ln, font=font, fill="white",
               stroke_width=8, stroke_fill=(0, 0, 0))
    bar = int((W - 160) * (idx + 1) / total)  # 진행 바
    d.rectangle((80, 120, 80 + bar, 136), fill="white")
    img.save(path)


def caption_png(text, idx, total, path, credit=""):
    """스톡 영상 위에 얹는 투명 자막: 노란 큰 글자 + 두꺼운 검은 테두리, 하단 1/3, 상단 진행 바."""
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(img)
    font = _font(112)
    lines = _wrap(d, text, font, W - 140)
    lh = 150; y0 = int(H * 0.62) - lh * len(lines) // 2
    for i, ln in enumerate(lines):
        w = d.textlength(ln, font=font); x = (W - w) / 2; y = y0 + i * lh
        d.text((x + 5, y + 8), ln, font=font, fill=(0, 0, 0, 170), stroke_width=12, stroke_fill=(0, 0, 0, 170))
        d.text((x, y), ln, font=font, fill=(255, 226, 0, 255), stroke_width=12, stroke_fill=(0, 0, 0, 255))
    if credit:  # 허락받은 클립의 원작자 출처 표기(화면 하단)
        cf = _font(46); ct = f"출처: {credit}"
        d.text(((W - d.textlength(ct, font=cf)) / 2, H - 230), ct, font=cf, fill=(255, 255, 255, 255),
               stroke_width=6, stroke_fill=(0, 0, 0, 255))
    bar = int((W - 160) * (idx + 1) / total)
    d.rounded_rectangle((80, 110, W - 80, 124), 7, fill=(255, 255, 255, 70))
    d.rounded_rectangle((80, 110, 80 + bar, 124), 7, fill=(255, 226, 0, 255))
    img.save(path)


async def _tts(text, path):
    import edge_tts
    await edge_tts.Communicate(text, VOICE, rate="+8%").save(str(path))


def _dur(path):
    out = subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                                   "-of", "csv=p=0", str(path)])
    return float(out)


def _run(*a):
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *map(str, a)], check=True)


def build(script, out_path, silent=False):
    work = pathlib.Path(out_path).with_suffix(""); work.mkdir(parents=True, exist_ok=True)
    clips, n, used = [], len(script["scenes"]), set()
    for i, sc in enumerate(script["scenes"]):
        png, aud, clip = work / f"{i}.png", work / f"{i}.mp3", work / f"{i}.mp4"
        card(sc["caption"], i, png, n)  # 스톡 실패 시 대체용
        if silent:
            _run("-f", "lavfi", "-i", "anullsrc=r=24000:cl=mono", "-t", 4, aud)
        else:
            asyncio.run(_tts(sc["narration"], aud))
        d = _dur(aud) + 0.25
        frames = int(d * 30)
        enc = ["-c:v", "libx264", "-preset", "veryfast", "-r", 30, "-video_track_timescale", 15360,
               "-c:a", "aac", "-ar", 44100, "-ac", 2]
        stock = sc.get("clip") or pexels.fetch(sc.get("visual"), work / f"{i}_stock.mp4", used)
        if stock:
            cap = work / f"{i}_cap.png"; caption_png(sc["caption"], i, n, cap, sc.get("credit", ""))
            _run("-stream_loop", -1, "-i", stock, "-loop", 1, "-i", cap, "-i", aud, "-t", d,
                 "-filter_complex",
                 f"[0:v]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},fps=30,"
                 f"eq=brightness=-0.10:saturation=1.1[v];[v][1:v]overlay=0:0,format=yuv420p[o]",
                 "-map", "[o]", "-map", "2:a", "-shortest", *enc, clip)
        else:
            _run("-loop", 1, "-i", png, "-i", aud, "-t", d, "-shortest",
                 "-vf", f"zoompan=z='1+0.0006*on':d={frames}:s={W}x{H}:fps=30,format=yuv420p", *enc, clip)
        clips.append(clip)
    lst = work / "list.txt"
    lst.write_text("".join(f"file '{c.resolve()}'\n" for c in clips))
    _run("-f", "concat", "-safe", 0, "-i", lst, "-c", "copy", "-movflags", "+faststart", out_path)
    return out_path
