"""장면 이미지 생성 (교체 가능한 제공자).

IMAGE_PROVIDER=pollinations (기본, 무료·키 없음·IP당 45초에 1장)  |  gemini (GEMINI_API_KEY, 유료)
같은 프롬프트는 캐시(해시)해서 재생성하지 않는다.
"""
import base64, hashlib, os, pathlib, time, urllib.parse
import requests

STYLE = ("candid smartphone photo, realistic, natural light, vertical 9:16, "
         "no text, no watermark, no logo, no face visible")
GEMINI_MODEL = os.getenv("GEMINI_IMAGE_MODEL", "gemini-2.5-flash-image")


def _pollinations(prompt, w, h, seed):
    url = "https://image.pollinations.ai/prompt/" + urllib.parse.quote(prompt)
    for attempt in range(30):
        r = requests.get(url, params={"width": w, "height": h, "seed": seed, "nologo": "true"}, timeout=180)
        if r.status_code == 200 and r.headers.get("content-type", "").startswith("image"):
            return r.content
        if r.status_code in (402, 429):  # 무료 한도: 안내된 시간만큼 대기 후 재시도
            wait = 46
            try:
                msg = r.json()["error"]["message"]
                import re
                m = re.search(r"Retry after (\d+)s", msg)
                wait = int(m.group(1)) + 2 if m else 46
            except Exception:
                pass
            time.sleep(wait); continue
        time.sleep(5 * (attempt + 1))
    raise RuntimeError(f"pollinations 실패: {r.status_code} {r.text[:200]}")


def _gemini(prompt, w, h, seed):
    key = os.environ["GEMINI_API_KEY"]
    r = requests.post(
        f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_MODEL}:generateContent",
        headers={"x-goog-api-key": key},
        json={"contents": [{"parts": [{"text": prompt + " Aspect ratio 9:16."}]}]}, timeout=180)
    r.raise_for_status()
    for part in r.json()["candidates"][0]["content"]["parts"]:
        if "inlineData" in part:
            return base64.b64decode(part["inlineData"]["data"])
    raise RuntimeError("gemini: 이미지 없음")


PROVIDERS = {"pollinations": _pollinations, "gemini": _gemini}


def generate(prompt, out_dir, w=720, h=1280, seed=7, provider=None, style=STYLE):
    provider = provider or os.getenv("IMAGE_PROVIDER", "pollinations")
    full = f"{prompt}, {style}" if style else prompt
    key = hashlib.sha1(f"{provider}|{full}|{w}x{h}|{seed}".encode()).hexdigest()[:12]
    path = pathlib.Path(out_dir) / f"{key}.jpg"
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        path.write_bytes(PROVIDERS[provider](full, w, h, seed))
    return path
