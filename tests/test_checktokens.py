from pipeline import checktokens


class R:
    def __init__(self, j): self._j = j
    def json(self): return self._j


def test_reports_missing_scope(monkeypatch):
    monkeypatch.setenv("YT_CLIENT_ID", "123-abcdef.apps.googleusercontent.com")
    monkeypatch.setenv("YT_CLIENT_SECRET", "s"); monkeypatch.setenv("YT_REFRESH_TOKEN", "r")
    monkeypatch.setattr(checktokens.requests, "post", lambda *a, **k: R({"access_token": "a"}))
    monkeypatch.setattr(checktokens.requests, "get",
                        lambda *a, **k: R({"scope": "https://www.googleapis.com/auth/blogger"}))
    line, ok = checktokens.check("YT")
    assert not ok and "blogger" in line and "abcdef" in line and "s" not in line.split("권한")[0].replace("클라이언트", "")


def test_reports_revoked(monkeypatch):
    monkeypatch.setenv("BLOG_CLIENT_ID", "x"); monkeypatch.setenv("BLOG_CLIENT_SECRET", "y")
    monkeypatch.setenv("BLOG_REFRESH_TOKEN", "z")
    monkeypatch.setattr(checktokens.requests, "post", lambda *a, **k: R(
        {"error": "invalid_grant", "error_description": "Token has been expired or revoked."}))
    line, ok = checktokens.check("BLOG")
    assert not ok and "invalid_grant" in line


def test_instagram_login_token(monkeypatch):
    monkeypatch.setenv("IG_ACCESS_TOKEN", "IGAAtok")
    monkeypatch.delenv("IG_USER_ID", raising=False)
    def get(url, params=None, **k):
        if "refresh" in url:
            return R({"access_token": "IGAAtok", "expires_in": 5184000})
        return R({"user_id": "1", "username": "me", "account_type": "BUSINESS"})
    monkeypatch.setattr(checktokens.requests, "get", get)
    from pipeline import upload
    monkeypatch.setattr(upload.requests, "get", get)
    line, ok = checktokens.check_instagram()
    assert ok and "@me" in line and "60" in line


def test_instagram_missing_is_skipped(monkeypatch):
    monkeypatch.delenv("IG_ACCESS_TOKEN", raising=False)
    assert checktokens.check_instagram()[1]
