import json
from types import SimpleNamespace as NS

from autolist import translate
from autolist.catalog import Product


class FakeMessages:
    def __init__(self, stop="end_turn"):
        self.stop, self.kw = stop, None

    def create(self, **kw):
        self.kw = kw
        text = json.dumps({"title_en": "Anua Toner 250ml", "title_ja": "【韓国直送】アヌア トナー"})
        return NS(stop_reason=self.stop, content=[NS(type="text", text=text)])


def client(stop="end_turn"):
    return NS(beta=NS(messages=FakeMessages(stop)))


def test_fill_titles_only_fills_empty():
    p = Product(sku="K1", name_ko="아누아 토너 250ml", title_ja="직접 쓴 제목")
    c = client()
    assert translate.fill_titles(p, client=c, log=lambda *_: None)
    assert p.title_en == "Anua Toner 250ml" and p.title_ja == "직접 쓴 제목"
    assert c.beta.messages.kw["model"] == "claude-opus-5-5"


def test_refusal_is_skipped_quietly():
    p = Product(sku="K1", name_ko="x")
    assert not translate.fill_titles(p, client=client("refusal"), log=lambda *_: None)
    assert p.title_en == ""
