"""장면별 이미지(pollinations) + 음성(edge-tts) -> ffmpeg 로 9:16 쇼츠 합성."""
import asyncio
import subprocess
import urllib.parse
from pathlib import Path
import requests
from . import config

W, H, FPS = 1080, 1920, 30


def wrap_subtitle(text, width=12):
    """한글 자막을 줄바꿈 (drawtext 용 단순 래핑)."""
    words, lines, cur = text.split(), [], ""
    for w in words:
        if cur and len(cur) + 1 + len(w) > width:
            lines.append(cur)
            cur = w
        else:
            cur = f"{cur} {w}".strip()
    if cur:
        lines.append(cur)
    return "\n".join(lines)


def escape_drawtext(s):
    return s.replace("\\", "\\\\").replace(":", "\\:").replace("'", "’").replace("%", "\\%")


def clip_cmd(img, audio, out, seconds, subtitle_file, font=config.FONT):
    """이미지 1장 -> 줌인(Ken Burns) + 자막 + 음성 한 컷."""
    frames = int(seconds * FPS)
    vf = (f"scale={W * 2}:{H * 2},zoompan=z='min(zoom+0.0008,1.25)':d={frames}:s={W}x{H}:fps={FPS},"
          f"drawtext=fontfile={font}:textfile={subtitle_file}:fontcolor=white:fontsize=72:"
          f"borderw=6:bordercolor=black:line_spacing=12:x=(w-text_w)/2:y=h*0.68")
    cmd = ["ffmpeg", "-y", "-loop", "1", "-i", str(img)]
    if audio:
        cmd += ["-i", str(audio)]
    else:
        cmd += ["-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono"]
    cmd += ["-vf", vf, "-t", str(seconds), "-r", str(FPS), "-c:v", "libx264", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-shortest", str(out)]
    return cmd


def concat_cmd(list_file, out):
    return ["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(list_file), "-c", "copy", str(out)]


def fetch_image(prompt, path, seed):
    q = urllib.parse.quote(prompt + ", vertical 9:16, photorealistic")
    url = f"https://image.pollinations.ai/prompt/{q}?width={W}&height={H}&seed={seed}&nologo=true"
    r = requests.get(url, timeout=120)
    r.raise_for_status()
    Path(path).write_bytes(r.content)


def make_voice(text, path):
    import edge_tts
    asyncio.run(edge_tts.Communicate(text, config.TTS_VOICE).save(str(path)))


def audio_seconds(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                          "-of", "default=nw=1:nk=1", str(path)], capture_output=True, text=True, check=True)
    return float(out.stdout.strip())


def render(plan, workdir, out_path):
    wd = Path(workdir)
    wd.mkdir(parents=True, exist_ok=True)
    clips = []
    for i, sc in enumerate(plan["scenes"]):
        img, voice, sub, clip = wd / f"s{i}.jpg", wd / f"s{i}.mp3", wd / f"s{i}.txt", wd / f"s{i}.mp4"
        fetch_image(sc["image_prompt"], img, seed=i + 1)
        make_voice(sc["narration"], voice)
        seconds = max(sc["seconds"], audio_seconds(voice) + 0.3)
        sub.write_text(wrap_subtitle(sc["subtitle"]), encoding="utf-8")
        subprocess.run(clip_cmd(img, voice, clip, seconds, sub), check=True, capture_output=True)
        clips.append(clip)
    lst = wd / "list.txt"
    lst.write_text("".join(f"file '{c.resolve()}'\n" for c in clips))
    subprocess.run(concat_cmd(lst, out_path), check=True, capture_output=True)
    return out_path
