"""상품 모음 페이지: 업로드된 영상의 상품을 data/shop.json 에 쌓고 shop/index.html 로 그린다.
GitHub Pages 주소: {PUBLIC_SITE_BASE}/shop/  → 유튜브·인스타 프로필 링크에 이 주소를 넣는다.
데이터(shop.json)와 화면(index.html)이 분리돼 있어, 나중에 디자인이나 서비스를 바꿔도 목록은 그대로 쓸 수 있다."""
import datetime as dt, html, json, os, pathlib

DATA = pathlib.Path("data/shop.json")
OUT = pathlib.Path("shop/index.html")
MAX = 300
DISCLOSURES = {
    "coupang": "이 페이지의 일부 링크는 쿠팡 파트너스 활동의 일환으로, 이에 따른 일정액의 수수료를 제공받습니다.",
    "naver": "이 페이지의 일부 링크는 네이버 쇼핑 커넥트 활동의 일환으로, 이에 따른 일정액의 수수료를 제공받습니다.",
}


def site_url():
    base = os.getenv("PUBLIC_SITE_BASE", "").rstrip("/")
    return f"{base}/shop/" if base else ""


def load(path=DATA):
    return json.loads(path.read_text()) if path.exists() else []


def add(entry, path=DATA):
    """맨 앞에 추가. 같은 id 가 있으면 최신 정보로 바꿔 맨 앞으로 올린다."""
    items = [i for i in load(path) if i.get("id") != entry["id"]]
    entry.setdefault("date", dt.date.today().isoformat())
    items.insert(0, entry)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(items[:MAX], ensure_ascii=False, indent=1))
    return items[:MAX]


def _card(i):
    e = lambda v: html.escape(str(v or ""), quote=True)
    img = (f'<img src="{e(i["image"])}" alt="" loading="lazy" referrerpolicy="no-referrer">'
           if i.get("image") else '<div class="noimg">🛍️</div>')
    pv = i.get("price")
    ptxt = f"{int(pv):,}원" if str(pv or "").isdigit() else str(pv or "")
    price = f'<p class="price">{e(ptxt)}</p>' if pv else ""
    video = f'<a class="sub" href="{e(i["video"])}" target="_blank" rel="noopener">영상 보기</a>' if i.get("video") else ""
    return (f'<li class="card" data-q="{e((i.get("name", "") + " " + i.get("title", "")).lower())}">{img}'
            f'<div class="body"><p class="name">{e(i.get("name"))}</p>{price}'
            f'<p class="meta">{e(i.get("date"))}{(" · " + e(i.get("title"))) if i.get("title") else ""}</p>'
            f'<div class="actions"><a class="btn" href="{e(i.get("link"))}" target="_blank" rel="sponsored nofollow noopener">상품 보기</a>{video}</div>'
            f'</div></li>')


def render(items=None, out=OUT):
    items = load() if items is None else items
    items = [i for i in items if i.get("link")]
    partners = sorted({i.get("partner", "coupang") for i in items}) or ["coupang"]
    notice = " ".join(DISCLOSURES.get(p, DISCLOSURES["coupang"]) for p in partners)
    cards = "\n".join(_card(i) for i in items) or '<li class="empty">아직 등록된 상품이 없어요. 곧 채워집니다.</li>'
    page = f"""<!doctype html>
<html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>여행·생활 상품 모음</title>
<meta name="description" content="여행 쇼츠와 생활 에피소드에 나온 상품을 한곳에 모았어요.">
<style>
:root{{--bg:#f7f7f8;--card:#fff;--text:#1d1d1f;--muted:#6b6b72;--line:#e5e5ea;--accent:#e4572e;--accent-text:#fff}}
@media (prefers-color-scheme:dark){{:root{{--bg:#111214;--card:#1c1d20;--text:#f2f2f4;--muted:#a0a0a8;--line:#2c2d31;--accent:#ff7a50;--accent-text:#111}}}}
*{{box-sizing:border-box}}body{{margin:0;background:var(--bg);color:var(--text);font-family:system-ui,-apple-system,"Apple SD Gothic Neo","Noto Sans KR",sans-serif;line-height:1.5}}
main{{max-width:640px;margin:0 auto;padding:24px 16px 48px}}h1{{font-size:1.4rem;margin:0 0 4px}}.lead{{color:var(--muted);margin:0 0 16px}}
.notice{{font-size:.8rem;color:var(--muted);background:var(--card);border:1px solid var(--line);border-radius:10px;padding:10px 12px;margin:0 0 16px}}
input{{width:100%;padding:12px 14px;border-radius:10px;border:1px solid var(--line);background:var(--card);color:var(--text);font-size:1rem;margin-bottom:16px}}
ul{{list-style:none;margin:0;padding:0;display:grid;gap:12px}}.card{{display:flex;gap:12px;background:var(--card);border:1px solid var(--line);border-radius:14px;padding:12px}}
.card img,.noimg{{width:96px;height:96px;flex:none;border-radius:10px;object-fit:cover;background:var(--line);display:grid;place-items:center;font-size:2rem}}
.body{{min-width:0;flex:1}}.name{{margin:0;font-weight:600;overflow:hidden;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical}}
.price{{margin:2px 0 0;font-weight:700}}.meta{{margin:2px 0 8px;font-size:.8rem;color:var(--muted);overflow:hidden;white-space:nowrap;text-overflow:ellipsis}}
.actions{{display:flex;gap:8px;flex-wrap:wrap}}.btn{{background:var(--accent);color:var(--accent-text);text-decoration:none;font-weight:700;padding:8px 14px;border-radius:8px}}
.sub{{color:var(--text);text-decoration:none;padding:8px 10px;border:1px solid var(--line);border-radius:8px}}.empty{{color:var(--muted);text-align:center;padding:32px 0}}
</style></head><body><main>
<h1>여행·생활 상품 모음</h1><p class="lead">여행 쇼츠와 생활 에피소드에 나온 상품을 최신순으로 모았어요.</p>
<p class="notice">{html.escape(notice)}</p>
<input id="q" type="search" placeholder="상품 검색" aria-label="상품 검색">
<ul id="list">
{cards}
</ul></main>
<script>document.getElementById('q').addEventListener('input',e=>{{const v=e.target.value.trim().toLowerCase();document.querySelectorAll('#list .card').forEach(c=>{{c.style.display=!v||c.dataset.q.includes(v)?'':'none'}})}});</script>
</body></html>
"""
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(page)
    return out
