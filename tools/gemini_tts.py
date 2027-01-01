"""제미나이 음성(TTS)으로 쇼츠 내레이션 만들기. 쇼츠 기준: 한국어 = 구글 AI Studio 음성 "Nika".

사용: python tools/gemini_tts.py job.json 결과폴더
job.json: {"voice": "Nika", "lines": ["문장1", "문장2", ...], "style": "(선택) 말투 지시"}
기준 방식(순환시간표 12/28): 대본 전체를 문장마다 <long pause> 로 이어 한 번에 만들고, 나중에 무음에서 잘라 쓴다.
결과: 결과폴더/all.wav (24kHz 16bit mono) + 로그. 키는 환경 변수 GEMINI_API_KEY, 출력하지 않는다.
"""
from __future__ import annotations

import base64
import json
import os
import sys
import time
import urllib.error
import urllib.request
import wave
from pathlib import Path

API = "https://generativelanguage.googleapis.com/v1beta"
MODELS = ["gemini-2.5-flash-preview-tts", "gemini-2.5-pro-preview-tts", "gemini-2.5-flash-tts"]


def post(url: str, key: str, body: dict) -> dict:
    req = urllib.request.Request(url, data=json.dumps(body).encode(), method="POST")
    req.add_header("x-goog-api-key", key)
    req.add_header("Content-Type", "application/json")
    with urllib.request.urlopen(req, timeout=300) as r:
        return json.loads(r.read().decode())


def speak(key: str, model: str, voice: str, text: str) -> bytes:
    body = {"contents": [{"parts": [{"text": text}]}],
            "generationConfig": {"responseModalities": ["AUDIO"],
                                 "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": voice}}}}}
    for attempt in range(4):
        try:
            res = post(f"{API}/models/{model}:generateContent", key, body)
            part = res["candidates"][0]["content"]["parts"][0]
            return base64.b64decode(part["inlineData"]["data"])
        except urllib.error.HTTPError as e:
            msg = e.read().decode(errors="replace")[:600]
            if e.code in (429, 500, 503) and attempt < 3:
                time.sleep(20 * (attempt + 1)); continue
            raise RuntimeError(f"{model} {voice}: HTTP {e.code} {msg}")
    raise RuntimeError("retries exhausted")


def save(pcm: bytes, path: Path) -> None:
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(24000); w.writeframes(pcm)


def main(argv: list[str]) -> int:
    job = json.loads(Path(argv[1]).read_text(encoding="utf-8"))
    out = Path(argv[2]); out.mkdir(parents=True, exist_ok=True)
    key = os.environ.get("GEMINI_API_KEY", "")
    if not key:
        print("GEMINI_API_KEY 없음"); return 1
    if job.get("voices"):                      # 음성 비교용: 같은 문장을 여러 음성으로
        model = job.get("model", MODELS[0]); bad = 0
        for v in job["voices"]:
            try:
                save(speak(key, model, v, "\n".join(job["lines"])), out / f"{v}.wav"); print("완료:", v)
            except Exception as e:  # noqa: BLE001
                bad += 1; print("실패:", v, str(e)[:300])
            time.sleep(21)
        return 1 if bad == len(job["voices"]) else 0
    voice = job.get("voice", "Nika")
    style = job.get("style", "")
    text = (style + "\n\n" if style else "") + "\n<long pause>\n".join(job["lines"])
    errors = []
    for model in [job["model"]] if job.get("model") else MODELS:
        try:
            pcm = speak(key, model, voice, text)
            save(pcm, out / "all.wav")
            print(f"완료: {model} / {voice} / {len(pcm) / 48000:.1f}초")
            (out / "log.txt").write_text(f"model={model}\nvoice={voice}\nlines={len(job['lines'])}\n", encoding="utf-8")
            if job.get("per_line"):
                for i, line in enumerate(job["lines"]):
                    save(speak(key, model, voice, (style + "\n\n" if style else "") + line), out / f"n{i:02d}.wav")
                    time.sleep(7)
                print("문장별 파일도 만듦")
            return 0
        except Exception as e:  # noqa: BLE001 - 다음 모델로
            errors.append(str(e)); print("실패:", str(e)[:400])
    (out / "log.txt").write_text("\n".join(errors), encoding="utf-8")
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
