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


def test_claude_missing_key(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    line, ok = checktokens.check_claude()
    assert not ok and line.startswith("CLAUDE")


def test_claude_low_credit(monkeypatch):
    import anthropic
    monkeypatch.setenv("ANTHROPIC_API_KEY", "k")
    msg = "Your credit balance is too low to access the Anthropic API."
    err = anthropic.BadRequestError.__new__(anthropic.BadRequestError)  # 응답 객체 없이 오류만 흉내
    Exception.__init__(err, msg)
    err.message, err.status_code = msg, 400
    def boom(self, **k): raise err
    from anthropic.resources.messages import Messages
    monkeypatch.setattr(Messages, "create", boom)
    line, ok = checktokens.check_claude()
    assert not ok and "크레딧 부족" in line


def test_status_new_then_remind_then_resolved():
    import datetime as dt
    d0 = dt.datetime(2026, 12, 14, 0, 0, tzinfo=dt.timezone.utc)
    bad = [("CLAUDE: ❌ 크레딧 부족", False), ("YT: ✅", True)]
    s0 = checktokens.build_status(bad, None, d0)
    assert s0["alert"] and s0["problems"][0]["first_seen"] == "2026-12-14"
    s1 = checktokens.build_status(bad, s0, d0 + dt.timedelta(days=1))
    assert not s1["alert"] and s1["problems"][0]["days"] == 1
    s3 = checktokens.build_status(bad, s1, d0 + dt.timedelta(days=3))
    assert s3["alert"] and "3일째" in s3["alert_reason"][0]
    s4 = checktokens.build_status([("CLAUDE: ✅", True), ("YT: ✅", True)], s3, d0 + dt.timedelta(days=4))
    assert not s4["alert"] and s4["resolved_today"] == ["CLAUDE"] and not s4["problems"]


def test_fb_token_days(monkeypatch):
    import time
    monkeypatch.setattr(checktokens.requests, "get",
                        lambda *a, **k: R({"data": {"is_valid": True, "expires_at": int(time.time()) + 20 * 86400 + 60}}))
    assert checktokens.fb_token_days("t") == 20
    monkeypatch.setattr(checktokens.requests, "get", lambda *a, **k: R({"data": {"is_valid": True, "expires_at": 0}}))
    assert checktokens.fb_token_days("t") is None
