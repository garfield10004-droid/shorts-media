"""나레이션 mp3 생성(edge-tts). dry-run 이고 네트워크 실패 시 무음으로 대체."""
import asyncio, subprocess

def synth(text, path, cfg, dry_run=False):
    try:
        import edge_tts
        asyncio.run(edge_tts.Communicate(text, cfg["voice"]).save(path))
        return
    except Exception as e:
        if not dry_run:
            raise RuntimeError(f"TTS 실패: {e}")
    secs = max(1.5, len(text) * 0.18)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i",
                    "anullsrc=r=24000:cl=mono", "-t", f"{secs:.2f}", "-q:a", "9", path], check=True)

def duration(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                          "-of", "csv=p=0", path], capture_output=True, text=True, check=True)
    return float(out.stdout.strip())
