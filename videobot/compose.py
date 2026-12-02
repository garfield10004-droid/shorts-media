"""장면별 프레임(Pillow) + 나레이션 -> 1080x1920 세로 mp4(ffmpeg)."""
import os, subprocess, io
from PIL import Image, ImageDraw, ImageFont, ImageFilter

def _font(cfg, size):
    for p in cfg["font_candidates"]:
        if os.path.exists(p):
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()

def _wrap(draw, text, font, maxw):
    lines, cur = [], ""
    for ch in text:
        if draw.textlength(cur + ch, font=font) > maxw and cur:
            lines.append(cur); cur = ch
        else:
            cur += ch
    return lines + [cur]

def _background(product, W, H):
    img = None
    src = product.get("image")
    if src:
        try:
            if src.startswith("http"):
                import requests
                img = Image.open(io.BytesIO(requests.get(src, timeout=15).content))
            elif os.path.exists(src):
                img = Image.open(src)
        except Exception:
            img = None
    if img is None:
        bg = Image.new("RGB", (W, H))
        d = ImageDraw.Draw(bg)
        for y in range(H):
            t = y / H
            d.line([(0, y), (W, y)], fill=(int(20 + 40 * t), int(60 + 70 * t), int(120 + 90 * t)))
        return bg
    img = img.convert("RGB")
    bg = img.resize((W, H)).filter(ImageFilter.GaussianBlur(40))
    s = min(W * 0.9 / img.width, H * 0.5 / img.height)
    fg = img.resize((int(img.width * s), int(img.height * s)))
    bg.paste(fg, ((W - fg.width) // 2, int(H * 0.18)))
    return bg

def frame(product, caption, footer, cfg, path):
    W, H = cfg["width"], cfg["height"]
    img = _background(product, W, H)
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    font = _font(cfg, 78)
    lines = _wrap(d, caption, font, W - 160)
    lh = 100
    top = int(H * 0.62)
    d.rounded_rectangle([60, top - 30, W - 60, top + lh * len(lines) + 30],
                        radius=36, fill=(0, 0, 0, 150))
    for i, ln in enumerate(lines):
        w = d.textlength(ln, font=font)
        d.text(((W - w) / 2, top + i * lh), ln, font=font, fill=(255, 255, 255, 255))
    ff = _font(cfg, 30)
    for i, ln in enumerate(_wrap(d, footer, ff, W - 120)):
        d.text((60, H - 150 + i * 40), ln, font=ff, fill=(255, 255, 255, 220))
    Image.alpha_composite(img.convert("RGBA"), ov).convert("RGB").save(path)

def build(product, script, audio_paths, durations, cfg, workdir, out_path):
    W, H, fps = cfg["width"], cfg["height"], cfg["fps"]
    clips = []
    for i, (sc, ap, dur) in enumerate(zip(script["scenes"], audio_paths, durations)):
        png = os.path.join(workdir, f"f{i}.png")
        frame(product, sc["caption"], cfg["disclosure"], cfg, png)
        clip = os.path.join(workdir, f"c{i}.mp4")
        t = dur + 0.4
        n = int(t * fps)
        vf = (f"zoompan=z='min(1+0.0006*on,1.12)':d={n}:s={W}x{H}:fps={fps},format=yuv420p")
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-loop", "1", "-i", png, "-i", ap,
                        "-vf", vf, "-af", "apad=pad_dur=0.4", "-t", f"{t:.2f}",
                        "-c:v", "libx264", "-preset", "veryfast", "-c:a", "aac", "-ar", "44100", "-ac", "2",
                        "-shortest", clip], check=True)
        clips.append(clip)
    lst = os.path.join(workdir, "list.txt")
    open(lst, "w").write("".join(f"file '{os.path.abspath(c)}'\n" for c in clips))
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", lst,
                    "-c", "copy", out_path], check=True)
