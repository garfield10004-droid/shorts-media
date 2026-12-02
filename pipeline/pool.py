"""허락받은 클립 풀 (비공개 저장소 CLIPS_REPO). 허락·증거·파일·내용설명이 모두 있는 클립만 반환한다.

저장소 구조(다른 세션의 tools/tracker.py 와 동일):
  permissions/tracker.csv  (id,platform,creator_handle,video_url,lang,status,...,proof,local_file,credit_text,notes)
  permissions/proof/*.png  (허락 DM 캡처)   clips/*.mp4
notes 칸에 클립 내용을 한 줄로 적어야 한다(자막을 내용에 맞추기 위해).
"""
import csv, os, pathlib, subprocess

ROOT = pathlib.Path("clips_pool")


def sync():
    repo, tok = os.getenv("CLIPS_REPO", "").strip(), os.getenv("CLIPS_REPO_TOKEN", "").strip()
    if not repo or not tok:
        return None
    if ROOT.exists():
        return ROOT
    r = subprocess.run(["git", "clone", "--depth", "1", f"https://x-access-token:{tok}@github.com/{repo}.git",
                        str(ROOT)], capture_output=True, text=True)
    if r.returncode:
        print("클립 저장소 클론 실패:", r.stderr.replace(tok, "***")[:200])
        return None
    return ROOT


def usable(min_n=3, root=None):
    root = pathlib.Path(root) if root else sync()
    tsv = root / "permissions" / "tracker.csv" if root else None
    if not tsv or not tsv.exists():
        return []
    out = []
    with open(tsv, encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            if r.get("status") != "granted" or not (r.get("notes") or "").strip():
                continue
            fp = root / r["local_file"] if r.get("local_file") else None
            pf = root / r["proof"] if r.get("proof") else None
            if fp and fp.exists() and pf and pf.exists():
                out.append({"id": r["id"], "file": fp, "notes": r["notes"].strip(),
                            "credit": (r.get("credit_text") or r.get("creator_handle") or "").strip()})
    return out if len(out) >= min_n else []
