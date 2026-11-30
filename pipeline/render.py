"""장면별 이미지(자막 카드) + TTS 음성 → 1080x1920 세로 영상."""
import asyncio, glob, pathlib, random, subprocess
from PIL import Image, ImageDraw, ImageFont

W, H = 1080, 1920
VOICE = "ko-KR-SunHiNeural"
PALETTES = [((255, 110, 90), (90, 40, 140)), ((40, 120, 255), (20, 20, 80)),
            ((255, 190, 60), (190, 60, 80)), ((40, 200, 150), (10, 70, 90)),
            ((250, 90, 160), (60, 30, 120))]


def _font(size):
    for pat in ("/usr/share/fonts/**/Nanum*Bold*.ttf", "/usr/share/fonts/**/NotoSansCJK*Bold*",
                "/usr/share/fonts/**/NanumGothic*.ttf", "/usr/share/fonts/**/wqy-zenhei.ttc"):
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
    clips, n = [], len(script["scenes"])
    for i, sc in enumerate(script["scenes"]):
        png, aud, clip = work / f"{i}.png", work / f"{i}.mp3", work / f"{i}.mp4"
        card(sc["caption"], i, png, n)
        if silent:
            _run("-f", "lavfi", "-i", "anullsrc=r=24000:cl=mono", "-t", 4, aud)
        else:
            asyncio.run(_tts(sc["narration"], aud))
        d = _dur(aud) + 0.25
        frames = int(d * 30)
        _run("-loop", 1, "-i", png, "-i", aud, "-t", d, "-shortest",
             "-vf", f"zoompan=z='1+0.0006*on':d={frames}:s={W}x{H}:fps=30,format=yuv420p",
             "-c:v", "libx264", "-preset", "veryfast", "-c:a", "aac", "-ar", 44100, "-ac", 2, clip)
        clips.append(clip)
    lst = work / "list.txt"
    lst.write_text("".join(f"file '{c.resolve()}'\n" for c in clips))
    _run("-f", "concat", "-safe", 0, "-i", lst, "-c", "copy", "-movflags", "+faststart", out_path)
    return out_path
