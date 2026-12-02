import pytest
from pipeline import upload


class R:
    def __init__(self, j): self._j = j; self.status_code = 200
    def json(self): return self._j
    def raise_for_status(self): pass


def _clear(monkeypatch):
    for k in ("TIKTOK_CLIENT_KEY", "TIKTOK_CLIENT_SECRET", "TIKTOK_REFRESH_TOKEN", "TIKTOK_ACCESS_TOKEN"):
        monkeypatch.delenv(k, raising=False)


def test_skip_without_creds(monkeypatch, tmp_path):
    _clear(monkeypatch)
    assert upload.tiktok(tmp_path / "x.mp4", "c") == "skip(no creds)"


def test_refresh_flow_and_upload(monkeypatch, tmp_path):
    _clear(monkeypatch)
    for k in ("TIKTOK_CLIENT_KEY", "TIKTOK_CLIENT_SECRET", "TIKTOK_REFRESH_TOKEN"):
        monkeypatch.setenv(k, "v")
    v = tmp_path / "a.mp4"; v.write_bytes(b"1234")
    calls = []

    def post(url, **kw):
        calls.append(url)
        if url.endswith("/oauth/token/"):
            return R({"access_token": "AT"})
        assert kw["headers"]["Authorization"] == "Bearer AT"
        assert kw["json"]["post_info"]["privacy_level"] == "SELF_ONLY"
        return R({"data": {"publish_id": "P1", "upload_url": "http://u"}, "error": {"code": "ok"}})
    monkeypatch.setattr(upload.requests, "post", post)
    monkeypatch.setattr(upload.requests, "put", lambda *a, **k: R({}))
    assert upload.tiktok(v, "cap") == "tiktok publish_id=P1"
    assert len(calls) == 2


def test_refresh_failure_raises(monkeypatch):
    _clear(monkeypatch)
    for k in ("TIKTOK_CLIENT_KEY", "TIKTOK_CLIENT_SECRET", "TIKTOK_REFRESH_TOKEN"):
        monkeypatch.setenv(k, "v")
    monkeypatch.setattr(upload.requests, "post", lambda *a, **k: R({"error": "invalid_grant"}))
    with pytest.raises(RuntimeError):
        upload.tiktok_token()


def test_init_error_raises(monkeypatch, tmp_path):
    _clear(monkeypatch)
    monkeypatch.setenv("TIKTOK_ACCESS_TOKEN", "AT")
    v = tmp_path / "a.mp4"; v.write_bytes(b"1")
    monkeypatch.setattr(upload.requests, "post", lambda *a, **k: R({"error": {"code": "unaudited_client_can_only_post_to_private_accounts", "message": "m"}}))
    with pytest.raises(RuntimeError):
        upload.tiktok(v, "c")
