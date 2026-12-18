import json
from unittest.mock import Mock

import pytest

from acl_factory.directed import ENDS, fit, key
from acl_factory.gateway import Budget, Denied
from acl_factory.lesson_v2 import generate, lesson_script, local_copy


def test_entire_course():
    stories = set()
    for n in range(1, 31):
        copy = local_copy(n)
        stories.add(copy["scene"])
        sections = lesson_script(n, copy)
        assert len(sections) == len(ENDS) == 12
        assert "welcome" in sections[0][0].text
        assert f"lesson {n}." in sections[0][1].text
        assert "homework" in sections[-1][0].text
        assert sum(line.gap >= 4 for block in sections for line in block) >= 20
        assert all(line.hidden for line in sections[6] if line.gap >= 4)
        if n > 1:
            assert f"lesson {n - 1}." in sections[2][0].text
        assert (n == 30) == ("finished" in sections[-1][1].text)
    assert len(stories) == 30


def test_price_and_critic(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "offline")
    monkeypatch.delenv("ZAI_API_KEY", raising=False)

    def respond(*args):
        req = args[-1]
        assert req["provider"]["max_price"] == {"prompt": 0, "completion": 0}
        assert req["model"] == "openrouter/free"
        text = (
            "PASS"
            if "Review this" in req["messages"][0]["content"]
            else json.dumps(local_copy(1))
        )
        return 200, {"choices": [{"message": {"content": text}}]}

    api = Budget(transport=respond)
    assert generate(1, api)[1] == "openrouter/free"
    with pytest.raises(Denied, match="not_free"):
        api.generate("openai/gpt-oss-20b", "abc", 10)


def test_failover(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "offline")
    monkeypatch.setenv("ZAI_API_KEY", "offline")
    monkeypatch.setattr("time.sleep", lambda _: None)
    api = Mock()
    api.blocked = {"zai"}
    api.generate.side_effect = [Denied("quota"), json.dumps(local_copy(1)), "PASS"]
    _copy, source, trace = generate(1, api)
    assert source == "openrouter/free" and trace[0] == "quota"
    assert api.generate.call_count == 3


def test_reject_unsafe_copy(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "offline")
    monkeypatch.setattr("time.sleep", lambda _: None)
    api = Mock()
    api.generate.return_value = json.dumps(
        dict(local_copy(1), scene="Send a password here.")
    )
    assert generate(1, api)[1] == "local"
    assert api.generate.call_count == 2


def test_overflow(tmp_path):
    blocks = lesson_script(1, local_copy(1))
    for line in blocks[0]:
        with (tmp_path / key(line)).open("wb") as f:
            f.truncate(48000 * 15)
    with pytest.raises(ValueError, match="overflow"):
        fit(blocks, 1, tmp_path)
