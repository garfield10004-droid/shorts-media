import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "tools"))
import yt_public_check as y


def test_ids_of():
    assert y.ids_of("https://youtube.com/shorts/rSPw-nPEclI, abcdefghijk abc") == ["rSPw-nPEclI", "abcdefghijk"]


def test_check_public_and_missing():
    def fetch(url):
        return {"items": [{"id": "AAAAAAAAAAA", "status": {"privacyStatus": "public"}}]}
    r = y.check(["AAAAAAAAAAA", "BBBBBBBBBBB"], "k", fetch)
    assert r == {"public": ["AAAAAAAAAAA"], "missing": ["BBBBBBBBBBB"]}
