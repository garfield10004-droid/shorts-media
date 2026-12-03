from types import SimpleNamespace as NS
from pipeline.jsonutil import ask_json


class FakeClient:
    def __init__(self, replies):
        self.replies, self.calls = list(replies), []
        self.messages = self

    def create(self, **kw):
        self.calls.append(kw["max_tokens"])
        return self.replies.pop(0)


def msg(text, stop):
    return NS(content=[NS(text=text)] if text else [NS(type="thinking")], stop_reason=stop)


def test_max_tokens_doubles_then_succeeds():
    c = FakeClient([msg("", "max_tokens"), msg("", "max_tokens"), msg('{"a": 1}', "end_turn")])
    assert ask_json("p", max_tokens=1000, client=c) == {"a": 1}
    assert c.calls == [1000, 2000, 4000]


def test_gives_up_after_tries():
    c = FakeClient([msg("", "max_tokens")] * 3)
    try:
        ask_json("p", max_tokens=1000, client=c)
        assert False
    except RuntimeError:
        pass
    assert len(c.calls) == 3
