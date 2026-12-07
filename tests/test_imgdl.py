import pytest
from pipeline import imgdl

JPG = b"\xff\xd8\xff" + b"0" * 100


class Resp:
    def __init__(self, content=JPG, ctype="image/jpeg", status=200):
        self.content, self.status_code, self.headers = content, status, {"Content-Type": ctype}

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(self.status_code)


def fetcher(resp=None, calls=None):
    def f(url, **kw):
        if calls is not None:
            calls.append(url)
        return resp or Resp()
    return f


@pytest.mark.parametrize("url,ok", [
    ("https://thumbnail.coupangcdn.com/thumbnails/remote/492x492ex/image/a.jpg", True),
    ("https://image7.coupangcdn.com/image/a.jpg", True),
    ("https://coupangcdn.com/a.jpg", True),
    ("http://thumbnail.coupangcdn.com/a.jpg", False),             # https 만
    ("https://evil.com/?x=coupangcdn.com", False),
    ("https://coupangcdn.com.evil.com/a.jpg", False),
    ("https://notcoupangcdn.com/a.jpg", False),
    ("https://user@evil.com@thumbnail.coupangcdn.com/a.jpg", False),
    ("ftp://thumbnail.coupangcdn.com/a.jpg", False),
])
def test_allowed_host(url, ok):
    assert imgdl.allowed_url(url) is ok


def test_download_saves_numbered_files(tmp_path):
    urls = ["https://thumbnail.coupangcdn.com/a.jpg", "https://image7.coupangcdn.com/b.jpg"]
    out = imgdl.download("951", urls, root=tmp_path, fetch=fetcher())
    assert [p.name for p in out] == ["01.jpg", "02.jpg"] and all(p.read_bytes() == JPG for p in out)
    assert out[0].parent == tmp_path / "951"


def test_download_picks_extension_from_content_type(tmp_path):
    out = imgdl.download("1", ["https://image7.coupangcdn.com/x"], root=tmp_path,
                         fetch=fetcher(Resp(ctype="image/webp")))
    assert out[0].name == "01.webp"


def test_download_bad_host_is_refused_before_any_request(tmp_path):
    calls = []
    with pytest.raises(ValueError, match="허용"):
        imgdl.download("1", ["https://thumbnail.coupangcdn.com/a.jpg", "https://evil.com/a.jpg"],
                       root=tmp_path, fetch=fetcher(calls=calls))
    assert calls == [] and not (tmp_path / "1").exists()


def test_download_rejects_non_image(tmp_path):
    with pytest.raises(ValueError, match="이미지"):
        imgdl.download("1", ["https://image7.coupangcdn.com/a"], root=tmp_path,
                       fetch=fetcher(Resp(b"<html>", "text/html")))


def test_download_rejects_oversized(tmp_path):
    with pytest.raises(ValueError, match="큽니다"):
        imgdl.download("1", ["https://image7.coupangcdn.com/a"], root=tmp_path,
                       fetch=fetcher(Resp(b"0" * (imgdl.MAX_BYTES + 1))))


@pytest.mark.parametrize("pid", ["../x", "a/b", "", "..", "x y"])
def test_download_rejects_unsafe_product_id(tmp_path, pid):
    with pytest.raises(ValueError, match="상품"):
        imgdl.download(pid, ["https://image7.coupangcdn.com/a"], root=tmp_path, fetch=fetcher())


def test_download_dedupes_and_caps_at_six(tmp_path):
    urls = [f"https://image7.coupangcdn.com/{i}.jpg" for i in range(9)] + ["https://image7.coupangcdn.com/0.jpg"]
    calls = []
    out = imgdl.download("1", urls, root=tmp_path, fetch=fetcher(calls=calls))
    assert len(out) == 6 and len(calls) == 6
