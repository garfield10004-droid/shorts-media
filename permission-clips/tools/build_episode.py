"""에피소드 설정(episodes/*.yaml)으로 세로 쇼츠 영상 + 업로드용 문구를 만든다.

사용 예:
  python tools/build_episode.py episodes/hidehouse_vs_box.yaml
  python tools/build_episode.py episodes/hidehouse_vs_box.yaml --check   # 검사만

허락(granted) 기록과 증거 캡처가 없는 클립이 하나라도 있으면 만들지 않는다.
"""
import argparse
import json
import shutil
import subprocess
import sys
import tempfile
import textwrap
from datetime import datetime
from pathlib import Path

import yaml

from common import ROOT, find_font, get_row, load_channel, read_tracker, resolve

W, H, FPS = 1080, 1920, 30


def esc(path):
    """ffmpeg 필터 인자 안의 경로 이스케이프 (Windows 드라이브 콜론 포함)."""
    return str(path).replace("\\", "/").replace(":", "\\:").replace("'", "\\'")


def wrap(text, width):
    lines = []
    for para in str(text).split("\n"):
        lines.extend(textwrap.wrap(para, width=width, break_long_words=True) or [""])
    return "\n".join(lines)


def validate(ep, rows):
    errors = []
    if not ep.get("clips"):
        errors.append("clips가 비어 있습니다.")
    for c in ep.get("clips", []):
        try:
            r = get_row(rows, c["id"])
        except SystemExit as e:
            errors.append(str(e))
            continue
        if r["status"] != "granted":
            errors.append(f"{c['id']} ({r['creator_handle']}): 허락 상태가 아닙니다 → {r['status']}")
            continue
        if not r["proof"] or not resolve(r["proof"]).exists():
            errors.append(f"{c['id']}: 허락 증거 캡처가 없습니다 ({r['proof'] or '미기록'})")
        if not r["local_file"] or not resolve(r["local_file"]).exists():
            errors.append(f"{c['id']}: 영상 파일이 없습니다 ({r['local_file'] or '미기록'})")
        if float(c.get("duration", 0)) <= 0:
            errors.append(f"{c['id']}: duration이 필요합니다.")
    music = ep.get("music")
    if music and not resolve(music).exists():
        errors.append(f"배경음악 파일이 없습니다: {music}")
    return errors


def drawtext(font, textfile, y, size, box_alpha, border=22):
    return (f"drawtext=fontfile='{esc(font)}':textfile='{esc(textfile)}':"
            f"fontsize={size}:fontcolor=white:line_spacing=12:"
            f"x=(w-text_w)/2:y={y}:box=1:boxcolor=black@{box_alpha}:boxborderw={border}")


def render_segment(src, start, dur, texts, font, out, tmp):
    filters = [
        f"scale={W}:{H}:force_original_aspect_ratio=increase",
        f"crop={W}:{H}",
        f"fps={FPS}",
        "setsar=1",
    ]
    for i, (text, y, size, alpha) in enumerate(texts):
        if not text:
            continue
        tf = Path(tmp) / f"{out.stem}_{i}.txt"
        tf.write_text(text, encoding="utf-8")
        filters.append(drawtext(font, tf, y, size, alpha))
    cmd = ["ffmpeg", "-v", "error", "-y", "-ss", str(start), "-t", str(dur), "-i", str(src),
           "-vf", ",".join(filters), "-an", "-c:v", "libx264", "-preset", "medium",
           "-crf", "19", "-pix_fmt", "yuv420p", str(out)]
    subprocess.run(cmd, check=True)


def build_post(ep, channel, credits):
    post = ep.get("post", {})
    tags = list(post.get("hashtags", [])) + list(channel.get("default_hashtags", []))
    tags = list(dict.fromkeys(tags))
    disclosure = channel.get("coupang_disclosure", "")
    products = post.get("products", [])

    lines = ["[캡션]", post.get("caption", "").strip(), "", " ".join(tags), ""]
    lines += ["[고정 댓글]", post.get("pinned_comment", "영상 속 아이템 모음 👇").strip()]
    for p in products:
        link = p.get("link") or f"(쿠팡 파트너스 링크 넣기 — 검색어: {p.get('keyword', p.get('name'))})"
        lines.append(f"· {p.get('name')}: {link}")
    lines += [disclosure, ""]
    lines += ["[영상 출처 — 설명란/댓글에 함께 표기]"] + [f"· {c}" for c in credits] + [""]
    lines += ["[상품 검색 키워드 — 쿠팡 파트너스에서 링크 생성용]"]
    lines += [f"· {p.get('name')}: {p.get('keyword', '')}" for p in products]
    missing = [p.get("name") for p in products if not p.get("link")]
    if missing:
        lines += ["", "⚠ 아직 링크가 없는 상품: " + ", ".join(missing)]
    return "\n".join(lines) + "\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("episode")
    ap.add_argument("--check", action="store_true", help="검사만 하고 만들지 않음")
    a = ap.parse_args()

    ep_path = resolve(a.episode)
    ep = yaml.safe_load(ep_path.read_text(encoding="utf-8"))
    channel = load_channel()
    rows = read_tracker()

    errors = validate(ep, rows)
    if errors:
        print("만들 수 없습니다. 아래를 먼저 해결해 주세요:")
        for e in errors:
            print("  - " + e)
        sys.exit(1)
    if a.check:
        print("검사 통과: 모든 클립이 허락·증거·파일을 갖추고 있습니다.")
        return

    font = find_font(channel)
    name = ep_path.stem
    out_dir = ROOT / "output" / name
    out_dir.mkdir(parents=True, exist_ok=True)
    loops = int(ep.get("loops", 1))
    top_text = wrap(ep.get("top_text", ""), 17)
    cta = wrap(ep.get("cta", ""), 22)

    tmp = tempfile.mkdtemp(prefix="ep_")
    try:
        segs = []
        clips = ep["clips"]
        for loop in range(loops):
            for i, c in enumerate(clips):
                r = get_row(rows, c["id"])
                is_last = loop == loops - 1 and i == len(clips) - 1
                texts = [
                    (top_text, 170, 64, 0.55),
                    (wrap(c.get("caption", ""), 15), "h*0.60", 70, 0.6),
                    (r["credit_text"], "h-150", 34, 0.35),
                ]
                if is_last and cta:
                    texts.append((cta, "h*0.78", 52, 0.7))
                seg = Path(tmp) / f"seg_{loop}_{i:02d}.mp4"
                render_segment(resolve(r["local_file"]), c.get("start", 0), c["duration"],
                               texts, font, seg, tmp)
                segs.append(seg)

        listfile = Path(tmp) / "list.txt"
        listfile.write_text("".join(f"file '{s.as_posix()}'\n" for s in segs), encoding="utf-8")
        video_only = Path(tmp) / "video.mp4"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0",
                        "-i", str(listfile), "-c", "copy", str(video_only)], check=True)

        final = out_dir / f"{name}.mp4"
        music = ep.get("music")
        if music:
            audio_in = ["-stream_loop", "-1", "-i", str(resolve(music))]
            af = ["-filter:a", f"volume={ep.get('music_volume', 0.8)}"]
        else:
            audio_in = ["-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo"]
            af = []
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(video_only), *audio_in,
                        "-map", "0:v", "-map", "1:a", *af, "-c:v", "copy", "-c:a", "aac",
                        "-b:a", "160k", "-shortest", "-movflags", "+faststart", str(final)],
                       check=True)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    used = {c["id"] for c in ep["clips"]}
    credit_rows = [get_row(rows, cid) for cid in dict.fromkeys(c["id"] for c in ep["clips"])]
    credits = [f"{r['credit_text']} {r['video_url']}" for r in credit_rows]
    (out_dir / "post.txt").write_text(build_post(ep, channel, credits), encoding="utf-8")
    (out_dir / "manifest.json").write_text(json.dumps({
        "episode": name, "built_at": datetime.now().isoformat(timespec="seconds"),
        "clips": sorted(used), "video": final.name,
    }, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"완료: {final.relative_to(ROOT)}")
    print(f"업로드 문구: {(out_dir / 'post.txt').relative_to(ROOT)}")
    if not music:
        print("참고: 배경음악 없이 만들었습니다. 업로드할 때 플랫폼 내 음원을 붙이세요.")


if __name__ == "__main__":
    main()
