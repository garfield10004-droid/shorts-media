"""블로그 대표 사진: Pixabay 검색 → 1200px JPEG로 저장 → 저장소(GitHub Pages)에 올려 공개 주소 반환.
Pixabay는 이미지 직접 링크(핫링크)를 금지하므로 반드시 내려받아 자체 주소로 제공한다."""
import io, os, re, subprocess, pathlib, datetime as dt
import requests

DIR = pathlib.Path("blog-images")


def search(query, key=None):
    key = key or os.getenv("PIXABAY_API_KEY", "").strip()
    if not key or not query:
        return None
    try:
        r = requests.get("https://pixabay.com/api/", params={
            "key": key, "q": query[:100], "image_type": "photo", "orientation": "horizontal",
            "safesearch": "true", "min_width": 1200, "per_page": 10}, timeout=20)
        r.raise_for_status()
        hits = r.json().get("hits", [])
    except Exception as e:
        print("pixabay 검색 실패:", e)
        return None
    return hits[0] if hits else None


def save(hit, slug, out_dir=DIR):
    from PIL import Image
    data = requests.get(hit.get("largeImageURL") or hit["webformatURL"], timeout=30).content
    im = Image.open(io.BytesIO(data)).convert("RGB")
    if im.width > 1200:
        im = im.resize((1200, int(im.height * 1200 / im.width)))
    out_dir.mkdir(exist_ok=True)
    path = out_dir / f"{dt.date.today():%Y%m%d}-{slug}.jpg"
    im.save(path, "JPEG", quality=85, optimize=True)
    return path


def slugify(text):
    s = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return (s or "post")[:60]


def push(path):
    """저장소에 커밋·푸시. 실패하면 False (그 경우 사진 없이 발행)."""
    cmds = [["git", "config", "user.name", "shorts-bot"],
            ["git", "config", "user.email", "bot@users.noreply.github.com"],
            ["git", "add", str(path)], ["git", "commit", "-m", f"blog image {path.name}"],
            ["git", "pull", "--rebase", "-q"], ["git", "push", "-q"]]
    for c in cmds:
        if subprocess.run(c).returncode != 0:
            print("이미지 푸시 실패:", " ".join(c))
            return False
    return True


def featured(query, title):
    """대표 사진 HTML 조각. 키가 없거나 실패하면 빈 문자열."""
    import html as h
    hit = search(query)
    if not hit:
        return ""
    try:
        path = save(hit, slugify(title))
    except Exception as e:
        print("이미지 저장 실패:", e)
        return ""
    if not push(path):
        return ""
    base = os.getenv("PUBLIC_SITE_BASE", "").rstrip("/")
    if not base:
        return ""
    url = f"{base}/{path.as_posix()}"
    credit = f'Photo: <a href="{h.escape(hit.get("pageURL", "https://pixabay.com"))}">{h.escape(hit.get("user", "Pixabay"))} / Pixabay</a>'
    return (f'<div style="text-align:center"><img src="{h.escape(url)}" alt="{h.escape(title)}" '
            f'style="max-width:100%;height:auto" /></div><p style="text-align:center;font-size:small">{credit}</p>\n')
