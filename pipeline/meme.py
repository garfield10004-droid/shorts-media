"""밈/썰 스타일 쇼츠 렌더러: 컷(사진 1장) + 큰 자막 + 줌 펀치/흔들림 + 효과음 + (선택) TTS.

사용: python -m pipeline.meme data/sidetable_sample.json out/images/manifest.json samples/sidetable.mp4
scene 필드: narration, caption([키워드]=노란 강조), fx(zoom|pan|shake)
"""
import asyncio, json, math, pathlib, random, subprocess, sys, wave
import numpy as np
from PIL import Image, ImageChops, ImageEnhance, ImageFilter

from pipeline.illust import (W, H, SR, FPS, caption_img, ease_back, tone, mix, noise_sweep,
                             _sum, pop_sfx, ding, SS)

VOICE = "ko-KR-SunHiNeural"
UP = 1.5  # 줌 여유를 위한 사전 확대 배율


def prep(path):
    im = Image.open(path).convert("RGB")
    iw, ih = im.size
    im = im.crop((0, 0, iw, int(ih * 0.95)))  # 무료 제공자의 하단 워터마크 제거
    iw, ih = im.size
    s = max(W / iw, H / ih)  # cover
    im = im.resize((int(iw * s * UP + .5), int(ih * s * UP + .5)), Image.LANCZOS)
    im = im.filter(ImageFilter.UnsharpMask(radius=2, percent=60, threshold=2))
    im = ImageEnhance.Contrast(im).enhance(1.08)
    return ImageEnhance.Color(im).enhance(1.10)


def frame_of(src, fx, t, dur, rnd):
    """src: 사전 확대 이미지. 컷 시간 t(초)에서의 1080x1920 프레임."""
    sw, sh = src.size
    u = min(t / dur, 1)
    punch = 0.16 * (1 - min(t / 0.35, 1) ** 2)  # 시작 0.35초 줌 펀치(빠르게 들어가다 안정)
    if fx == "pan":
        z, dx, dy = 1.0 + 0.06 + 0.05 * u + punch * .5, (u - .5) * 0.10, 0
    elif fx == "shake":
        k = max(0, 1 - t / 0.7)
        z = 1.0 + 0.10 + 0.08 * u + punch
        dx, dy = rnd.uniform(-1, 1) * 0.03 * k, rnd.uniform(-1, 1) * 0.03 * k
    else:
        z, dx, dy = 1.0 + 0.04 + 0.08 * u + punch, 0, 0
    vw, vh = sw / UP / z, sh / UP / z  # 보이는 영역(원본 해상도 기준 = W,H/z)
    vw, vh = vw * UP / 1, vh * UP / 1
    vw, vh = W * UP / z, H * UP / z
    cx = sw / 2 + dx * sw; cy = sh / 2 + dy * sh
    x0 = min(max(cx - vw / 2, 0), sw - vw); y0 = min(max(cy - vh / 2, 0), sh - vh)
    return src.resize((W, H), Image.BILINEAR, box=(x0, y0, x0 + vw, y0 + vh))


def tts(text, path):
    import os, edge_tts
    px = os.getenv("HTTPS_PROXY") or os.getenv("https_proxy")  # 샌드박스 프록시 환경 대응(Actions에선 없음)
    asyncio.run(edge_tts.Communicate(text, VOICE, rate="+10%", proxy=px).save(str(path)))


def _dur(path):
    return float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)]))


def _load_pcm(path):
    raw = subprocess.check_output(["ffmpeg", "-v", "error", "-i", str(path), "-f", "s16le", "-ar", str(SR), "-ac", "1", "-"])
    return np.frombuffer(raw, np.int16).astype(np.float64) / 32768


def bgm(total, vol):
    n = int(total * SR); tr = np.zeros(n); beat = 60 / 96; bar = beat * 4
    chords = [(196, 246.9, 293.7), (220, 261.6, 329.6), (174.6, 220, 261.6), (196, 246.9, 293.7)]
    k = 0
    while k * bar < total:
        ch = chords[k % 4]
        for f in ch: mix(tr, tone(f / 2, bar * 1.05, .05, (1, .4, .15)), k * bar)
        for j in range(8): mix(tr, tone(ch[[0, 2, 1, 2, 0, 2, 1, 2][j]] * 2, beat * .45, .045, (1, .3)), k * bar + j * beat / 2)
        mix(tr, tone(ch[0] / 4, beat * 1.5, .12, (1, .5)), k * bar)
        k += 1
    kd = int(.16 * SR)
    kick = np.sin(2 * np.pi * (55 + 90 * np.exp(-np.linspace(0, 1, kd) * 14)) * np.arange(kd) / SR) * .2 * np.exp(-np.linspace(0, 6, kd))
    for b in np.arange(0, total, beat * 2): mix(tr, kick, b)
    return tr * vol


def whoosh(): return noise_sweep(.28, 400, 3200, .13)
def boom(): return _sum(tone(52, .7, .55, (1, .5, .2)), np.random.RandomState(2).randn(int(.12 * SR)) * .25 * np.linspace(1, 0, int(.12 * SR)))
def crash():
    n = int(.7 * SR); x = np.diff(np.random.RandomState(5).randn(n + 1)) * .35
    return x * np.exp(-np.linspace(0, 7, n))


def build_audio(starts, durs, fxs, voices, total, path):
    tr = bgm(total, 0.55 if any(voices) else 1.0)
    for i, (s0, fx) in enumerate(zip(starts, fxs)):
        mix(tr, whoosh(), max(0, s0 - .12)) if i else None
        mix(tr, pop_sfx(), s0 + .22)
        if fx == "shake": mix(tr, boom(), s0); mix(tr, crash(), s0 + .02)
    mix(tr, ding(), starts[-1] + .5)
    for s0, v in zip(starts, voices):
        if v is not None: mix(tr, _load_pcm(v) * 0.95, s0 + .1)
    tr *= np.minimum(1, (total - np.arange(len(tr)) / SR) / 1.0)
    tr = tr / max(1e-6, np.abs(tr).max()) * .9
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR); w.writeframes((tr * 32767).astype(np.int16).tobytes())


def build(script, images, out_path, work="out/meme_work", use_tts=True):
    work = pathlib.Path(work); work.mkdir(parents=True, exist_ok=True)
    sc = script["scenes"]; voices, durs = [], []
    for i, s in enumerate(sc):
        v = None
        if use_tts:
            try:
                v = work / f"v{i}.mp3"; tts(s["narration"], v)
            except Exception as e:
                print("TTS 사용 불가 → 무음 타이밍:", type(e).__name__); v = None; use_tts = False
        voices.append(v)
        durs.append(max(1.7, (_dur(v) + .35) if v else len(s["narration"]) * .17 + 0.9))
    starts = [sum(durs[:i]) for i in range(len(durs))]; total = sum(durs)
    wav = work / "mix.wav"
    build_audio(starts, durs, [s.get("fx", "zoom") for s in sc], voices, total, wav)

    srcs = [prep(images[i]) for i in range(len(sc))]
    caps = [caption_img(s["caption"], 100) for s in sc]
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    vig = 1 - 0.40 * (((xx - W / 2) / (W / 2)) ** 2 + ((yy - H / 2) / (H / 2)) ** 2) / 2
    low = np.clip((yy - 950) / 750, 0, 1) * 0.50  # 하단 어둡게(자막 가독성)
    shade = Image.fromarray((np.clip(vig * (1 - low), 0, 1) * 255).astype(np.uint8)).convert("RGB")
    grains = [Image.fromarray(np.clip(128 + np.random.RandomState(i).randn(H, W) * 8, 0, 255).astype(np.uint8)).convert("RGB") for i in range(5)]
    white = Image.new("RGB", (W, H), "white")
    rnd = random.Random(3)

    ff = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS),
                           "-i", "-", "-i", str(wav), "-c:v", "libx264", "-preset", "medium", "-crf", "24", "-pix_fmt", "yuv420p",
                           "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", "-shortest", str(out_path)], stdin=subprocess.PIPE)
    for n in range(int(total * FPS)):
        T = n / FPS
        i = max(k for k, s0 in enumerate(starts) if s0 <= T + 1e-9)
        t = T - starts[i]; fx = sc[i].get("fx", "zoom")
        fr = frame_of(srcs[i], fx, t, durs[i], rnd)
        if fx == "shake" and t < 0.12:  # 충격 플래시
            fr = Image.blend(fr, white, 0.7 * (1 - t / 0.12))
        fr = ImageChops.multiply(fr, shade)
        fr = ImageChops.soft_light(fr, grains[n % 5])
        # 팝인 자막 (화면 중하단)
        u = min(max((t - 0.12) / 0.28, 0), 1)
        if u > 0:
            s_ = (0.55 + 0.45 * ease_back(u)) * 0.5
            ci = caps[i].resize((max(1, int(caps[i].width * s_)), max(1, int(caps[i].height * s_))), Image.BILINEAR)
            ci.putalpha(ci.getchannel("A").point(lambda v: int(v * min(1, u * 3))))
            fr = fr.convert("RGBA"); fr.alpha_composite(ci, ((W - ci.width) // 2, 1480 - ci.height)); fr = fr.convert("RGB")
        ff.stdin.write(fr.tobytes())
    ff.stdin.close(); ff.wait()
    return out_path, total


if __name__ == "__main__":
    script = json.load(open(sys.argv[1])); man = {int(k): v for k, v in json.load(open(sys.argv[2])).items()}
    print(build(script, man, sys.argv[3], use_tts="--no-tts" not in sys.argv))
