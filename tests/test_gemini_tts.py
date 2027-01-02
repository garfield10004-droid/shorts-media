import base64, io, json, sys, urllib.error, wave
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import gemini_tts as g


def wav_bytes(n=480):
    b = io.BytesIO()
    with wave.open(b, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(24000); w.writeframes(b"\x01\x00" * n)
    return b.getvalue()


def test_find_voice_exact_first():
    def req(url, key, body=None):
        assert "search=Nika" in url
        return {"voices": [{"id": "v1", "displayName": "Nikander"}, {"id": "v2", "displayName": "Nika"}]}
    hits = g.find_voice("k", "Nika", req)
    assert g.voice_id(hits[0]) == "v2"


def test_speak_new_then_old_config_and_wav_strip():
    calls = []
    def req(url, key, body=None):
        cfg = body["generationConfig"]["speechConfig"]["voiceConfig"]
        calls.append(cfg)
        if "voice" in cfg:
            raise urllib.error.HTTPError(url, 400, "bad", {}, io.BytesIO(b"no"))
        return {"candidates": [{"content": {"parts": [{"inlineData": {"data": base64.b64encode(wav_bytes()).decode()}}]}}]}
    pcm = g.speak("k", "m", "v2", "안녕", req, sleep=lambda s: None)
    assert len(pcm) == 960 and calls[0] == {"voice": "v2"} and "prebuiltVoiceConfig" in calls[1]


def test_run_job_writes_named_wav(tmp_path):
    def req(url, key, body=None):
        assert "<long pause>" in body["contents"][0]["parts"][0]["text"]
        return {"candidates": [{"content": {"parts": [{"inlineData": {"data": base64.b64encode(b"\x00\x00" * 100).decode()}}]}}]}
    assert g.run_job("k", {"name": "VP-07-api", "lines": ["가", "나"]}, "v2", tmp_path, req, sleep=lambda s: None)
    assert (tmp_path / "VP-07-api.wav").is_file()


def test_job_file_valid():
    spec = json.loads((Path(__file__).resolve().parents[1] / "tools/tts_jobs/0102-P3.json").read_text(encoding="utf-8"))
    assert spec["voice"] == "Nika" and all(j["lines"][-1] == "오늘도 고마워요" for j in spec["jobs"])
