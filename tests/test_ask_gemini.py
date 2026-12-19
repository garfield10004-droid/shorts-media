import importlib.util
import io
import json
import urllib.error
from datetime import datetime
from pathlib import Path

import pytest

_spec = importlib.util.spec_from_file_location("ask_gemini", Path(__file__).parent.parent / "tools" / "ask_gemini.py")
g = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(g)

OK = {"candidates": [{"content": {"parts": [{"text": "생각중", "thought": True}, {"text": "연결 확인"}]}}]}


def http_error(code, body="{}"):
    return urllib.error.HTTPError("u", code, "x", {}, io.BytesIO(body.encode()))


def test_extract_text_skips_thoughts():
    assert g.extract_text(OK) == "연결 확인"


def test_extract_text_blocked():
    with pytest.raises(g.GeminiError, match="SAFETY"):
        g.extract_text({"promptFeedback": {"blockReason": "SAFETY"}})


def test_pick_flash_model_prefers_stable_latest_non_lite():
    models = [
        {"name": "models/gemini-3.5-flash-lite", "supportedGenerationMethods": ["generateContent"]},
        {"name": "models/gemini-3.8-flash", "supportedGenerationMethods": ["generateContent"]},
        {"name": "models/gemini-3.9-flash-preview", "supportedGenerationMethods": ["generateContent"]},
        {"name": "models/gemini-3.8-flash-live", "supportedGenerationMethods": ["generateContent"]},
        {"name": "models/gemini-4-pro", "supportedGenerationMethods": ["generateContent"]},
        {"name": "models/text-embedding-9", "supportedGenerationMethods": ["embedContent"]},
    ]
    assert g.pick_flash_model(models) == "gemini-3.8-flash"
    assert g.pick_flash_model([]) is None


def test_call_retries_on_429(monkeypatch):
    calls = []

    def fake(method, url, key, body=None, timeout=120):
        calls.append(url)
        if len(calls) < 3:
            raise http_error(429)
        return OK

    monkeypatch.setattr(g, "_request", fake)
    assert g.call("POST", "u", "k", {}, sleep=lambda s: None) == OK
    assert len(calls) == 3


def test_ask_falls_back_when_model_missing(monkeypatch):
    seen = []

    def fake(method, url, key, body=None, timeout=120):
        seen.append(url)
        if url.endswith("/models?pageSize=200"):
            return {"models": [{"name": "models/gemini-3.6-flash", "supportedGenerationMethods": ["generateContent"]}]}
        if "gemini-flash-latest" in url:
            raise http_error(404, '{"error": "not found"}')
        return OK

    monkeypatch.setattr(g, "_request", fake)
    monkeypatch.delenv("GEMINI_MODEL", raising=False)
    answer, model = g.ask("안녕", "k", sleep=lambda s: None)
    assert answer == "연결 확인" and model == "gemini-3.6-flash"
    assert "gemini-3.6-flash:generateContent" in seen[-1]


def test_build_body_with_image(tmp_path):
    img = tmp_path / "a.png"
    img.write_bytes(b"\x89PNG")
    body = g.build_body("질문", [img])
    parts = body["contents"][0]["parts"]
    assert parts[0]["text"] == "질문"
    assert parts[1]["inline_data"]["mime_type"] == "image/png"
    assert "제미나이" in body["system_instruction"]["parts"][0]["text"]


def test_save_log_names_and_no_key(tmp_path):
    now = datetime(2026, 12, 19, 15, 50, tzinfo=g.KST)
    p1 = g.save_log(tmp_path, "집게핀 검수/v4", "질문", "답", "gemini-3.8-flash", [], now)
    p2 = g.save_log(tmp_path, "집게핀 검수/v4", "질문", "답", "gemini-3.8-flash", [], now)
    assert p1.name == "제미나이-문답-20261219-1550-집게핀-검수-v4.md"
    assert p2.name.endswith("-2.md")
    assert "## 제미나이 답" in p1.read_text(encoding="utf-8")


def test_main_without_key(monkeypatch, capsys):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    assert g.main(["안녕"]) == 2


def test_main_prints_answer_and_logs(monkeypatch, tmp_path, capsys):
    monkeypatch.setenv("GEMINI_API_KEY", "secret-key")
    monkeypatch.setenv("GEMINI_LOG_DIR", str(tmp_path))
    monkeypatch.setattr(g, "_request", lambda *a, **k: OK)
    assert g.main(["안녕", "--title", "시험"]) == 0
    out = capsys.readouterr()
    assert "연결 확인" in out.out
    logs = list(tmp_path.glob("*.md"))
    assert len(logs) == 1 and "secret-key" not in logs[0].read_text(encoding="utf-8")


def test_call_retries_on_timeout(monkeypatch):
    n = []

    def fake(method, url, key, body=None, timeout=300):
        n.append(1)
        if len(n) == 1:
            raise TimeoutError("read timed out")
        return OK

    monkeypatch.setattr(g, "_request", fake)
    assert g.call("POST", "u", "k", {}, sleep=lambda s: None) == OK


def test_call_gives_up_cleanly_on_repeated_timeout(monkeypatch):
    def fake(*a, **k):
        raise TimeoutError("read timed out")

    monkeypatch.setattr(g, "_request", fake)
    with pytest.raises(g.GeminiError, match="연결 실패"):
        g.call("POST", "u", "k", {}, retries=1, sleep=lambda s: None)
