"""제미나이 음성(TTS)으로 쇼츠 내레이션 만들기. 쇼츠 기준: 한국어 = 구글 AI Studio 음성 "Nika".

"Nika" 는 기본 30개 음성(Kore·Puck 등)에 없고 확장 음성 라이브러리(Extended Voice Library)에 있다.
그래서 먼저 GET /v1beta/voices?search=Nika 로 음성 ID 를 찾아 speechConfig.voiceConfig.voice 에 넣는다.

사용:
  python tools/gemini_tts.py --voices Nika            # 음성 ID 찾기만 (키·연결 점검 겸)
  python tools/gemini_tts.py 작업.json 결과폴더        # 녹음
작업.json (하나):  {"voice": "Nika", "name": "VP-07-api", "lines": ["문장1", ...], "style": "(선택)"}
작업.json (여러 개): {"voice": "Nika", "jobs": [{"name": "VP-07-api", "lines": [...]}, ...]}
기준 방식(순환시간표 12/28): 대본 전체를 문장마다 <long pause> 로 이어 한 번에 만들고, 생성기가 무음에서 잘라 쓴다.
결과: 결과폴더/<name>.wav (24kHz 16bit mono, 없으면 all.wav) + <name>.log.txt. 키는 환경 변수 GEMINI_API_KEY, 출력하지 않는다.
외부 라이브러리 없이 표준 라이브러리만 쓴다.
"""
from __future__ import annotations

import base64
import io
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import wave
from pathlib import Path

API = "https://generativelanguage.googleapis.com/v1beta"
MODELS = ["gemini-3.8-flash-tts", "gemini-3.1-flash-tts-preview", "gemini-2.5-pro-preview-tts", "gemini-2.5-flash-preview-tts"]


def request(url: str, key: str, body: dict | None = None) -> dict:
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method="POST" if data else "GET")
    req.add_header("x-goog-api-key", key)
    if data:
        req.add_header("Content-Type", "application/json")
    with urllib.request.urlopen(req, timeout=300) as r:
        return json.loads(r.read().decode())


def find_voice(key: str, name: str, req=request) -> list[dict]:
    """확장 음성 라이브러리에서 이름으로 찾기. 이름이 정확히 같은 것을 앞에."""
    found, token = [], ""
    for _ in range(10):
        q = {"search": name, "pageSize": "100"}
        if token:
            q["pageToken"] = token
        res = req(f"{API}/voices?{urllib.parse.urlencode(q)}", key)
        found += res.get("voices", [])
        token = res.get("nextPageToken", "")
        if not token:
            break
    label = lambda v: str(v.get("displayName") or v.get("name") or v.get("id") or "")
    exact = [v for v in found if label(v).split("/")[-1].lower() == name.lower()]
    return exact + [v for v in found if v not in exact]


def voice_id(v: dict) -> str:
    return str(v.get("id") or v.get("voiceId") or v.get("name", "")).split("/")[-1]


def to_pcm(data: bytes) -> bytes:
    """응답이 WAV(RIFF) 면 소리 부분만, 아니면 그대로(L16)."""
    if data[:4] == b"RIFF":
        with wave.open(io.BytesIO(data)) as w:
            return w.readframes(w.getnframes())
    return data


def speak(key: str, model: str, voice: str, text: str, req=request, sleep=time.sleep) -> bytes:
    cfgs = [{"voice": voice}, {"prebuiltVoiceConfig": {"voiceName": voice}}]   # 새 방식(확장 음성) → 옛 방식
    last = ""
    for cfg in cfgs:
        body = {"contents": [{"role": "user", "parts": [{"text": text}]}],
                "generationConfig": {"responseModalities": ["AUDIO"], "speechConfig": {"voiceConfig": cfg}}}
        for attempt in range(4):
            try:
                res = req(f"{API}/models/{model}:generateContent", key, body)
                part = res["candidates"][0]["content"]["parts"][0]
                return to_pcm(base64.b64decode(part["inlineData"]["data"]))
            except urllib.error.HTTPError as e:
                last = f"HTTP {e.code} {e.read().decode(errors='replace')[:400]}"
                if e.code in (429, 500, 503) and attempt < 3:
                    sleep(20 * (attempt + 1)); continue
                break
    raise RuntimeError(f"{model} {voice}: {last}")


def save(pcm: bytes, path: Path) -> None:
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(24000); w.writeframes(pcm)


def resolve(key: str, voice: str, req=request) -> str:
    """'Nika' 같은 이름 → 확장 음성 ID. 기본 30개 음성 이름이거나 못 찾으면 이름 그대로."""
    try:
        hits = find_voice(key, voice, req)
    except Exception as e:  # noqa: BLE001 - 목록 API 가 없으면 이름 그대로 시도
        print("음성 목록 조회 실패:", str(e)[:200]); return voice
    if hits:
        print(f"음성 '{voice}' → ID {voice_id(hits[0])} ({hits[0].get('displayName', '')}, {hits[0].get('languageCodes', hits[0].get('languageCode', ''))})")
        return voice_id(hits[0])
    print(f"음성 '{voice}' 목록에 없음 → 이름 그대로 시도"); return voice


def run_job(key: str, job: dict, voice: str, out: Path, req=request, sleep=time.sleep) -> bool:
    name = job.get("name", "all")
    style = job.get("style", "")
    text = (style + "\n\n" if style else "") + "\n<long pause>\n".join(job["lines"])
    errors = []
    for model in [job["model"]] if job.get("model") else MODELS:
        try:
            pcm = speak(key, model, voice, text, req, sleep)
            save(pcm, out / f"{name}.wav")
            print(f"완료: {name} / {model} / {len(pcm) / 48000:.1f}초 / 문장 {len(job['lines'])}")
            (out / f"{name}.log.txt").write_text(f"model={model}\nvoice={voice}\nlines={len(job['lines'])}\n", encoding="utf-8")
            return True
        except Exception as e:  # noqa: BLE001 - 다음 모델로
            errors.append(str(e)); print("실패:", str(e)[:300])
    (out / f"{name}.log.txt").write_text("\n".join(errors), encoding="utf-8")
    return False


def main(argv: list[str]) -> int:
    key = os.environ.get("GEMINI_API_KEY", "")
    if not key:
        print("GEMINI_API_KEY 없음"); return 1
    if len(argv) >= 3 and argv[1] == "--voices":
        hits = find_voice(key, argv[2])
        for v in hits[:20]:
            print(voice_id(v), "|", v.get("displayName", ""), "|", v.get("languageCodes", v.get("languageCode", "")), "|", v.get("gender", ""))
        print(f"{len(hits)}개")
        return 0 if hits else 1
    spec = json.loads(Path(argv[1]).read_text(encoding="utf-8"))
    out = Path(argv[2]); out.mkdir(parents=True, exist_ok=True)
    voice = resolve(key, spec.get("voice", "Nika"))
    jobs = spec.get("jobs") or [spec]
    ok = 0
    for i, job in enumerate(jobs):
        if i:
            time.sleep(7)
        ok += run_job(key, job, voice, out)
    print(f"{ok}/{len(jobs)} 완료")
    return 0 if ok == len(jobs) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
