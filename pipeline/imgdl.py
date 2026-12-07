"""쿠팡 이미지 서버(coupangcdn.com)의 사진만 받아 products/<상품번호>/NN.<확장자> 로 저장.
PC 세션에 `python tools/download_images.py` 만 허용하면 되도록 받을 수 있는 주소를 좁게 제한한다."""
import pathlib, re, urllib.parse

import requests

HOST = "coupangcdn.com"
MAX_IMAGES = 6
MAX_BYTES = 15 * 1024 * 1024
EXT = {"image/jpeg": "jpg", "image/jpg": "jpg", "image/png": "png", "image/webp": "webp"}


def allowed_url(url):
    """https 이고 호스트가 coupangcdn.com 또는 그 하위 도메인일 때만 True(사용자 정보·포트 우회 거절)."""
    try:
        u = urllib.parse.urlsplit(url)
    except ValueError:
        return False
    if u.scheme != "https" or u.username or u.password or u.port not in (None, 443):
        return False
    h = (u.hostname or "").lower()
    return h == HOST or h.endswith("." + HOST)


def download(pid, urls, root="products", fetch=requests.get):
    if not re.fullmatch(r"[0-9A-Za-z_-]+", str(pid)):
        raise ValueError(f"상품 번호가 올바르지 않습니다: {pid!r} (영문·숫자·-_ 만)")
    urls = list(dict.fromkeys(urls))[:MAX_IMAGES]
    bad = [u for u in urls if not allowed_url(u)]
    if bad:
        raise ValueError(f"허용되지 않은 주소입니다(https://*.{HOST} 만 가능): {bad[0]}")
    if not urls:
        raise ValueError("받을 이미지 주소가 없습니다")
    d = pathlib.Path(root) / str(pid)
    files = []
    for i, u in enumerate(urls, 1):
        r = fetch(u, timeout=30, headers={"User-Agent": "Mozilla/5.0"})
        r.raise_for_status()
        ctype = r.headers.get("Content-Type", "").split(";")[0].strip().lower()
        if ctype not in EXT:
            raise ValueError(f"이미지가 아닙니다({ctype or '알 수 없음'}): {u}")
        if len(r.content) > MAX_BYTES:
            raise ValueError(f"파일이 너무 큽니다(>{MAX_BYTES // 1024 // 1024}MB): {u}")
        files.append((i, EXT[ctype], r.content))
    d.mkdir(parents=True, exist_ok=True)
    out = []
    for i, ext, data in files:
        p = d / f"{i:02d}.{ext}"
        p.write_bytes(data)
        out.append(p)
    return out
