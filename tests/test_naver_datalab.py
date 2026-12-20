import io
import json

import pytest

from pipeline import naver_datalab as nd


class FakeResp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def test_missing_keys(monkeypatch):
    monkeypatch.delenv("NAVER_CLIENT_ID", raising=False)
    monkeypatch.delenv("NAVER_CLIENT_SECRET", raising=False)
    with pytest.raises(nd.DatalabError):
        nd.search_trend(["구두"])


def test_search_trend_request(monkeypatch):
    nd._mode.clear()
    monkeypatch.setenv("NAVER_CLIENT_ID", "id123")
    monkeypatch.setenv("NAVER_CLIENT_SECRET", "sec456")
    seen = {}

    def fake(req, timeout=0):
        seen["url"] = req.full_url
        seen["headers"] = dict(req.header_items())
        seen["body"] = json.loads(req.data)
        return FakeResp(json.dumps({"results": [{"title": "구두", "data": [{"ratio": 50}, {"ratio": 100}]}]}).encode())

    monkeypatch.setattr(nd.urllib.request, "urlopen", fake)
    resp = nd.search_trend(["구두"])
    assert seen["url"].endswith("/search-trend/v1/search")
    assert seen["headers"]["X-ncp-apigw-api-key-id"] == "id123"
    assert seen["headers"]["X-ncp-apigw-api-key"] == "sec456"
    assert seen["body"]["keywordGroups"] == [{"groupName": "구두", "keywords": ["구두"]}]
    assert nd.summarize(resp) == ["구두: 최근 100.0 / 평균 75.0 (2개)"]


def test_main_never_prints_keys(monkeypatch, capsys):
    nd._mode.clear()
    monkeypatch.setenv("NAVER_CLIENT_ID", "id123")
    monkeypatch.setenv("NAVER_CLIENT_SECRET", "sec456")

    def boom(req, timeout=0):
        raise nd.urllib.error.HTTPError(req.full_url, 401, "x", {}, io.BytesIO(b"bad key id123 sec456"))

    monkeypatch.setattr(nd.urllib.request, "urlopen", boom)
    assert nd.main(["check"]) == 1
    out = capsys.readouterr().out
    assert "id123" not in out and "sec456" not in out


def test_fallback_to_old_endpoint(monkeypatch):
    monkeypatch.setenv("NAVER_CLIENT_ID", "id123")
    monkeypatch.setenv("NAVER_CLIENT_SECRET", "sec456")
    nd._mode.clear()
    urls = []

    def fake(req, timeout=0):
        urls.append(req.full_url)
        if "ntruss" in req.full_url:
            raise nd.urllib.error.HTTPError(req.full_url, 401, "x", {}, io.BytesIO(b"no"))
        assert dict(req.header_items())["X-naver-client-id"] == "id123"
        return FakeResp(b'{"results": []}')

    monkeypatch.setattr(nd.urllib.request, "urlopen", fake)
    nd.search_trend(["구두"])
    assert urls[-1] == "https://openapi.naver.com/v1/datalab/search"
    assert nd.mode().startswith("openapi")
    nd._mode.clear()
