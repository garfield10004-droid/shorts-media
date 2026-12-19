"""제미나이(Gemini API)에게 바로 묻고 답을 받는 도구. 지니 PC의 Claude Code가 쓴다.

준비 (한 번만): 환경 변수 GEMINI_API_KEY 에 제미나이 API 키를 넣는다. 키는 채팅에 붙이지 않는다.
  - Windows: 명령 프롬프트에서  setx GEMINI_API_KEY "키"  실행 후 창을 새로 연다.
  - 선택: GEMINI_LOG_DIR = 구글 드라이브 PC 동기화 폴더 안의 폴더 경로 → 문답 기록이 드라이브에 올라가 미도리도 본다.
  - 선택: GEMINI_MODEL = 쓸 모델 이름 (기본 gemini-flash-latest, 없으면 무료 Flash 모델을 자동으로 고름)

사용 예:
  python tools/ask_gemini.py "이 대본 첫 문장 더 짧게 고쳐 줘: ..."
  python tools/ask_gemini.py --title 집게핀검수 --file 요청서.md --image 프레임1.jpg --image 프레임2.jpg
  python tools/ask_gemini.py --check          # 키·모델 연결만 점검

결과: 답을 화면에 출력하고, 질문·답을 GEMINI_LOG_DIR(기본 ~/ai-log/gemini)에
"제미나이-문답-YYYYMMDD-HHMM-제목.md" 로 저장한다. 키는 출력·저장하지 않는다.
외부 라이브러리 없이 표준 라이브러리만 쓴다.
"""
from __future__ import annotations

import argparse
import base64
import json
import mimetypes
import os
import re
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

API = "https://generativelanguage.googleapis.com/v1beta"
DEFAULT_MODEL = "gemini-flash-latest"
KST = timezone(timedelta(hours=9))
SYSTEM = (
    "너는 지니의 AI 팀원 제미나이야. 클로드가 지니의 일(쇼핑 숏폼, 쇼피·쿠팡 상품, 블로그 글 등)을 "
    "조율하면서 너에게 묻는다. 한국어로, 결론부터 짧고 분명하게 답해. 모르는 것은 모른다고 말하고 "
    "지어내지 마. 영상 파일 재생·오디오 청취·웹사이트 직접 접속은 못 한다는 점을 감안해."
)


class GeminiError(RuntimeError):
    pass


def _request(method: str, url: str, key: str, body: dict | None = None, timeout: int = 300) -> dict:
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header("x-goog-api-key", key)
    if data is not None:
        req.add_header("Content-Type", "application/json")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def call(method: str, url: str, key: str, body: dict | None = None, retries: int = 3, sleep=time.sleep) -> dict:
    """요청을 보내고, 무료 한도 초과(429)·서버 혼잡(5xx)이면 잠시 쉬었다 다시 시도한다."""
    for attempt in range(retries + 1):
        try:
            return _request(method, url, key, body)
        except urllib.error.HTTPError as e:
            detail = e.read().decode("utf-8", "replace")[:500]
            if e.code in (429, 500, 502, 503, 504) and attempt < retries:
                sleep(5 * (attempt + 1) * (2 if e.code == 429 else 1))
                continue
            raise GeminiError(f"HTTP {e.code}: {detail}") from None
        except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
            if attempt < retries:
                sleep(3 * (attempt + 1))
                continue
            raise GeminiError(f"연결 실패: {getattr(e, 'reason', e)}") from None
    raise GeminiError("재시도 횟수 초과")


def _version_key(name: str) -> tuple:
    nums = re.findall(r"\d+(?:\.\d+)?", name)
    return tuple(float(n) for n in nums[:1]) or (0.0,)


def pick_flash_model(models: list[dict]) -> str | None:
    """generateContent 를 지원하는 Flash 계열(무료 등급) 중 정식·최신 모델을 고른다."""
    bad = ("image", "live", "tts", "audio", "transcribe", "translate", "embedding", "exp")
    cands = []
    for m in models:
        name = m.get("name", "").removeprefix("models/")
        if "generateContent" not in m.get("supportedGenerationMethods", []):
            continue
        if "flash" not in name or any(b in name for b in bad):
            continue
        cands.append(name)
    if not cands:
        return None
    stable = [c for c in cands if "preview" not in c] or cands
    stable.sort(key=lambda n: (_version_key(n), "lite" not in n), reverse=True)
    return stable[0]


def list_models(key: str, sleep=time.sleep) -> list[dict]:
    return call("GET", f"{API}/models?pageSize=200", key, sleep=sleep).get("models", [])


def build_body(prompt: str, images: list[Path]) -> dict:
    parts: list[dict] = [{"text": prompt}]
    for img in images:
        mime = mimetypes.guess_type(img.name)[0] or "image/jpeg"
        parts.append({"inline_data": {"mime_type": mime, "data": base64.b64encode(img.read_bytes()).decode()}})
    return {
        "system_instruction": {"parts": [{"text": SYSTEM}]},
        "contents": [{"role": "user", "parts": parts}],
    }


def extract_text(resp: dict) -> str:
    cands = resp.get("candidates") or []
    if not cands:
        reason = (resp.get("promptFeedback") or {}).get("blockReason", "답 없음")
        raise GeminiError(f"제미나이가 답하지 않음: {reason}")
    parts = (cands[0].get("content") or {}).get("parts") or []
    text = "".join(p.get("text", "") for p in parts if not p.get("thought")).strip()
    if not text:
        raise GeminiError(f"빈 답 (finishReason={cands[0].get('finishReason')})")
    return text


def ask(prompt: str, key: str, model: str | None = None, images: list[Path] | None = None,
        sleep=time.sleep) -> tuple[str, str]:
    """(답, 실제로 쓴 모델) 을 돌려준다. 지정 모델이 없으면(404) Flash 모델을 자동으로 골라 다시 묻는다."""
    model = model or os.environ.get("GEMINI_MODEL") or DEFAULT_MODEL
    body = build_body(prompt, images or [])
    try:
        resp = call("POST", f"{API}/models/{model}:generateContent", key, body, sleep=sleep)
    except GeminiError as e:
        if not str(e).startswith("HTTP 404"):
            raise
        alt = pick_flash_model(list_models(key, sleep=sleep))
        if not alt or alt == model:
            raise
        model = alt
        resp = call("POST", f"{API}/models/{model}:generateContent", key, body, sleep=sleep)
    return extract_text(resp), model


def save_log(log_dir: Path, title: str, prompt: str, answer: str, model: str, images: list[Path],
             now: datetime | None = None) -> Path:
    now = now or datetime.now(KST)
    safe = re.sub(r"[\\/:*?\"<>|\s]+", "-", title).strip("-")[:40] or "질문"
    log_dir.mkdir(parents=True, exist_ok=True)
    path = log_dir / f"제미나이-문답-{now:%Y%m%d-%H%M}-{safe}.md"
    n = 2
    while path.exists():
        path = log_dir / f"제미나이-문답-{now:%Y%m%d-%H%M}-{safe}-{n}.md"
        n += 1
    img_line = f"\n첨부 이미지: {', '.join(i.name for i in images)}\n" if images else ""
    path.write_text(
        f"# 클로드 → 제미나이 문답 ({now:%Y-%m-%d %H:%M} KST, 모델 {model})\n{img_line}\n"
        f"## 질문\n\n{prompt}\n\n## 제미나이 답\n\n{answer}\n",
        encoding="utf-8",
    )
    return path


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="제미나이에게 바로 묻기")
    ap.add_argument("prompt", nargs="?", help="질문 내용")
    ap.add_argument("--file", action="append", default=[], help="질문에 붙일 텍스트 파일 (여러 번 가능)")
    ap.add_argument("--image", action="append", default=[], help="첨부 이미지 jpg/png (여러 번 가능)")
    ap.add_argument("--title", default="", help="기록 파일 이름에 넣을 짧은 제목")
    ap.add_argument("--model", default=None, help="모델 이름 (기본: GEMINI_MODEL 또는 gemini-flash-latest)")
    ap.add_argument("--no-log", action="store_true", help="기록 파일을 남기지 않음")
    ap.add_argument("--check", action="store_true", help="키·모델 연결만 점검")
    a = ap.parse_args(argv)

    key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not key:
        print("GEMINI_API_KEY 환경 변수가 없습니다. tools/ask_gemini.py 맨 위 준비 안내를 보세요.", file=sys.stderr)
        return 2

    if a.check:
        a.prompt, a.no_log = "연결 점검입니다. '연결 확인'이라고만 답해 주세요.", True

    prompt = a.prompt or ""
    for f in a.file:
        prompt += f"\n\n--- 첨부: {Path(f).name} ---\n{Path(f).read_text(encoding='utf-8')}"
    if not a.prompt and not sys.stdin.isatty() and not a.file:
        prompt = sys.stdin.read()
    if not prompt.strip():
        ap.error("질문 내용이 없습니다")

    images = [Path(p) for p in a.image]
    for img in images:
        if not img.is_file():
            ap.error(f"이미지 파일 없음: {img}")

    try:
        answer, model = ask(prompt, key, a.model, images)
    except GeminiError as e:
        print(f"제미나이 호출 실패: {e}", file=sys.stderr)
        return 1

    print(answer)
    if not a.no_log:
        log_dir = Path(os.environ.get("GEMINI_LOG_DIR") or Path.home() / "ai-log" / "gemini")
        path = save_log(log_dir, a.title or (a.prompt or "질문")[:20], prompt, answer, model, images)
        print(f"\n[기록 저장: {path}]", file=sys.stderr)
    elif a.check:
        print(f"[모델: {model}]", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
