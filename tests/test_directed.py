import json
from unittest.mock import Mock
from uuid import uuid4

import pytest

from acl_factory.directed import ENDS, fit, key
from acl_factory.gateway import Budget, Denied
from acl_factory.lesson_budget import RemoteLedger
from acl_factory.lesson_v2 import generate, lesson_script, local_copy, parse_copy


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


@pytest.fixture
def accounts(monkeypatch):
    for k in (
        "ZAI_API_KEY",
        "OPENROUTER_API_KEY",
        "GROQ_API_KEY",
        "CLOUDFLARE_API_TOKEN",
    ):
        monkeypatch.setenv(k, "test")
    monkeypatch.setenv("CLOUDFLARE_ACCOUNT_ID", "a" * 32)
    ledger = RemoteLedger()
    ledger.request = Mock(
        side_effect=lambda **kw: "ok" if "ticket" in kw else str(uuid4())
    )
    return ledger


def answer(model, text):
    return 200, {"model": model, "choices": [{"message": {"content": text}}]}, {}


def draft():
    return dict(
        local_copy(1),
        quiz_a="Greet your new neighbor.",
        quiz_b="Your friend helped you. Respond politely.",
        scene="The panda teaches a cooking class.",
        first="Greet the panda.",
        second="Thank your teacher.",
        grammar="Greetings work without a subject.",
    )


def test_price_and_critic(accounts):
    def respond(host, path, token, body):
        if host == "openrouter.ai":
            assert body["provider"]["max_price"] == {"prompt": 0, "completion": 0}
            assert body["model"] == "openrouter/free"
            assert "你好" in body["messages"][0]["content"]
            return answer("other/critic", "PASS")
        assert body["model"] == "glm-4.7-flash"
        return answer(body["model"], json.dumps(draft()))

    api = Budget(transport=respond, ledger=accounts)
    data, source, trace = generate(1, api)
    assert source == "glm-4.7-flash" and trace[-1] == "reviewed by openrouter/free"
    blocks = lesson_script(1, data)
    for group in blocks:
        assert any(v in line.text for line in group for v in data.values())
    assert accounts.request.call_count == 4
    with pytest.raises(Denied, match="not_free"):
        api.generate("cf/gpt-oss-20b", "abc", 10)


def test_failover(accounts):
    transport = Mock(
        side_effect=[
            (429, {}, {"Retry-After": "120"}),
            (503, {}, {}),
            answer("openai/gpt-oss-20b", json.dumps(draft())),
            answer("@cf/openai/gpt-oss-120b", "PASS"),
        ]
    )
    api = Budget(transport=transport, ledger=accounts)
    _, source, trace = generate(1, api)
    assert source == "openai/gpt-oss-20b" and trace[-1] == "reviewed by cf/gpt-oss-120b"
    assert accounts.request.call_args_list[1].kwargs["wait"] == 120
    assert "a" * 32 in transport.call_args.args[1]
    assert sum(api.calls.values()) == 4


def test_outage_and_quota(accounts):
    transport = Mock(return_value=(429, {}, {}))
    assert generate(2, Budget(transport, ledger=accounts))[:2] == (
        local_copy(2),
        "local",
    )
    assert transport.call_count <= 4
    for reason in ("quota", "disabled", "broken"):
        accounts.request.side_effect = None
        accounts.request.return_value = reason
        api = Budget(transport=Mock(), ledger=accounts)
        assert generate(1, api)[1] == "local"
        api.transport.assert_not_called()


@pytest.mark.parametrize(
    "bad", ["Send a password here.", "字", "https://example.com", "hi", None]
)
def test_reject_unsafe_copy(bad):
    with pytest.raises((ValueError, TypeError)):
        parse_copy(json.dumps(dict(draft(), scene=bad)))


def test_no_self_review(accounts, monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY")
    monkeypatch.delenv("CLOUDFLARE_API_TOKEN")
    for model, decision in [
        ("z-ai/glm-4.7-flash:free", "PASS"),
        ("other/critic", "FAIL"),
    ]:
        transport = Mock(
            side_effect=[
                answer("glm-4.7-flash", json.dumps(draft())),
                answer(model, decision),
            ]
            * 2
        )
        assert generate(1, Budget(transport, ledger=accounts))[1] == "local"
    monkeypatch.delenv("OPENROUTER_API_KEY")
    api = Budget(transport=Mock(), ledger=accounts)
    assert generate(1, api)[1] == "local"
    api.transport.assert_not_called()


def test_overflow(tmp_path):
    blocks = lesson_script(1, local_copy(1))
    for line in blocks[0]:
        with (tmp_path / key(line)).open("wb") as f:
            f.truncate(48000 * 15)
    with pytest.raises(ValueError, match="overflow"):
        fit(blocks, 1, tmp_path)


def test_free_router_requires_distinct_models(accounts, monkeypatch):
    for k in ("GROQ_API_KEY", "CLOUDFLARE_API_TOKEN", "ZAI_API_KEY"):
        monkeypatch.delenv(k)
    for model, expected in [
        ("example/author:free", "local"),
        ("example/critic:free", "openrouter/free"),
    ]:
        api = Budget(
            transport=Mock(
                side_effect=[
                    answer("example/author:free", json.dumps(draft())),
                    answer(model, "PASS"),
                ]
            ),
            ledger=accounts,
        )
        assert generate(1, api)[1] == expected
        assert api.transport.call_args_list[0].args[3]["response_format"] == {
            "type": "json_object"
        }
