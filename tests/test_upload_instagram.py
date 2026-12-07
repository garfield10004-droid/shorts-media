import pytest
from pipeline import upload


class R:
    def __init__(self, j): self._j = j
    def json(self): return self._j


def test_instagram_login_flow(monkeypatch):
    monkeypatch.setenv("IG_ACCESS_TOKEN", "IGAAtok"); monkeypatch.delenv("IG_USER_ID", raising=False)
    calls = []
    def get(url, params=None, **k):
        calls.append(url)
        return R({"user_id": "42"}) if url.endswith("/me") else R({"status_code": "FINISHED"})
    def post(url, data=None, **k):
        calls.append(url)
        return R({"id": "c1"}) if url.endswith("/media") else R({"id": "m9"})
    monkeypatch.setattr(upload.requests, "get", get); monkeypatch.setattr(upload.requests, "post", post)
    assert upload.instagram("https://x/v.mp4", "cap", poll=0) == "instagram media_id=m9"
    assert all(u.startswith("https://graph.instagram.com") for u in calls) and any("/42/media" in u for u in calls)


def test_instagram_error_is_readable(monkeypatch):
    monkeypatch.setenv("IG_ACCESS_TOKEN", "EAAtok"); monkeypatch.setenv("IG_USER_ID", "7")
    monkeypatch.setattr(upload.requests, "get", lambda url, **k: R({"error": {"message": "no"}}) if "instagram.com" in url
                        else R({"username": "me"}))
    monkeypatch.setattr(upload.requests, "post", lambda *a, **k: R({"error": {"code": 190, "message": "expired"}}))
    with pytest.raises(RuntimeError, match="190"):
        upload.instagram("https://x/v.mp4", "cap", poll=0)


def test_instagram_processing_error(monkeypatch):
    monkeypatch.setenv("IG_ACCESS_TOKEN", "IGAAtok"); monkeypatch.setenv("IG_USER_ID", "7")
    monkeypatch.setattr(upload.requests, "post", lambda *a, **k: R({"id": "c1"}))
    monkeypatch.setattr(upload.requests, "get", lambda url, **k: R({"user_id": "7"}) if url.endswith("/me")
                        else R({"status_code": "ERROR", "status": "bad format"}))
    with pytest.raises(RuntimeError, match="bad format"):
        upload.instagram("https://x/v.mp4", "cap", poll=0)


def test_facebook_token_finds_linked_account(monkeypatch):
    monkeypatch.delenv("IG_USER_ID", raising=False)
    def get(url, params=None, **k):
        if "graph.instagram.com" in url:
            return R({"error": {"message": "Invalid OAuth access token"}})
        return R({"data": [{"name": "page"}, {"name": "p2", "instagram_business_account": {"id": "1784", "username": "jj"}}]})
    monkeypatch.setattr(upload.requests, "get", get)
    assert upload.ig_account("EAAtok") == (upload.FB_HOST, "1784", "jj", "facebook")
