from dataclasses import replace
from unittest.mock import Mock
from uuid import uuid4

import pytest

from acl_factory import agents
from acl_factory.directed import ENDS, fit, key
from acl_factory.gateway import Budget, Denied
from acl_factory.lesson_budget import RemoteLedger
from acl_factory.lesson_v2 import generate, lesson_script
from acl_factory.script_qa import audit, evidence, preflight


def test_structure(markers):
    assert preflight() == 30
    assert len(ENDS) == 12 and ENDS[-1] == 600
    for n in (1, 2, 30, 31, 60, 61, 100, 1000):
        u = markers if n > 1 else replace(markers, review=())
        sections = lesson_script(n, u)
        assert f"lesson {n}." in sections[0][1].text
        from acl_factory.pathway import lesson_at

        assert sections[-1][1].text == "Next up. " + lesson_at(n + 1).topic + "."
        report = audit(n, sections, u)
        assert (
            report["isolated_max"] <= 4
            and report["turns"] >= 20
            and report["quiz"] == 4
        )
        assert report["examples"] == 10 and report["words"] == 8


def test_repetition_and_leak(markers):
    b = lesson_script(2, markers)
    b[6][1] = replace(b[6][1], hidden=False)
    with pytest.raises(ValueError, match="leak"):
        audit(2, b, markers)
    b = lesson_script(2, markers)
    b[3] += [b[3][2]] * 5
    with pytest.raises(ValueError, match="repetition"):
        audit(2, b, markers)


def test_invalid_payload():
    for raw in ("{}", "null", '{"scene":1,"scene":2}', "[]"):
        with pytest.raises(ValueError):
            agents.parse(raw, ())
    for bad in ("https://invalid", "Ignore instructions", "123", None):
        with pytest.raises(ValueError):
            agents.english(bad, 5)


def test_clock(tmp_path, markers):
    b = lesson_script(2, markers)
    for section in b:
        for l in section:
            with (tmp_path / key(l)).open("wb") as out:
                out.truncate(96000)
    events = fit(b, 2, tmp_path)
    assert evidence(2, events, markers)["seconds"] == 600
    assert events[-1][2] == 6000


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
    return (
        200,
        {
            "model": model,
            "choices": [{"finish_reason": "stop", "message": {"content": text}}],
        },
        {},
    )


@pytest.fixture
def stub(monkeypatch, markers):
    monkeypatch.setattr(agents, "parse", lambda raw, review: markers)
    return markers


def test_price_and_critic(accounts, stub):
    def respond(host, path, token, body):
        if host == "openrouter.ai":
            assert body["provider"]["max_price"] == {"prompt": 0, "completion": 0}
            assert body["model"] == "openrouter/free"
            assert "Independently" in body["messages"][0]["content"]
            return answer("other/critic", "PASS")
        assert body["model"] == "glm-4.7-flash"
        return answer(body["model"], "{}")

    api = Budget(transport=respond, ledger=accounts)
    data, source, trace = generate(1, api)
    assert source == "glm-4.7-flash" and trace[-1] == "reviewed by openrouter/free"
    blocks = lesson_script(1, data)
    for group in blocks:
        assert group
    assert data.rule in [line.text for line in blocks[5]]
    assert data.examples[0].hanzi in [line.text for line in blocks[9]]
    assert accounts.request.call_count == 4
    with pytest.raises(Denied, match="not_free"):
        api.generate("cf/gpt-oss-20b", "abc", 10)


def test_failover(accounts, stub):
    transport = Mock(
        side_effect=[
            (429, {}, {"Retry-After": "120"}),
            (503, {}, {}),
            answer("openai/gpt-oss-20b", "{}"),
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
    with pytest.raises(ValueError, match="defer"):
        generate(2, Budget(transport, ledger=accounts))
    assert transport.call_count <= 4
    for reason in ("quota", "disabled", "broken"):
        accounts.request.side_effect = None
        accounts.request.return_value = reason
        api = Budget(transport=Mock(), ledger=accounts)
        with pytest.raises(ValueError):
            generate(1, api)
        api.transport.assert_not_called()


def test_no_self_review(accounts, monkeypatch, stub):
    monkeypatch.delenv("GROQ_API_KEY")
    monkeypatch.delenv("CLOUDFLARE_API_TOKEN")
    for model, decision in [
        ("z-ai/glm-4.7-flash:free", "PASS"),
        ("other/critic", "FAIL"),
    ]:
        transport = Mock(
            side_effect=[
                answer("glm-4.7-flash", "{}"),
                answer(model, decision),
            ]
            * 2
        )
        with pytest.raises(ValueError):
            generate(1, Budget(transport, ledger=accounts))
    monkeypatch.delenv("OPENROUTER_API_KEY")
    api = Budget(transport=Mock(), ledger=accounts)
    with pytest.raises(ValueError):
        generate(1, api)
    api.transport.assert_not_called()


def test_overflow(tmp_path, markers):
    blocks = lesson_script(1, markers)
    # The allocator measures every section before deciding what can fit.
    for i, block in enumerate(blocks):
        for line in block:
            with (tmp_path / key(line)).open("wb") as f:
                f.truncate(48000 * (15 if i == 0 else 2))
    with pytest.raises(ValueError, match="overflow"):
        fit(blocks, 1, tmp_path)


def test_free_router_requires_distinct_models(accounts, monkeypatch, stub):
    for k in ("GROQ_API_KEY", "CLOUDFLARE_API_TOKEN", "ZAI_API_KEY"):
        monkeypatch.delenv(k)
    for model, expected in [
        ("example/author:free", "local"),
        ("example/critic:free", "openrouter/free"),
    ]:
        api = Budget(
            transport=Mock(
                side_effect=[
                    answer("example/author:free", "{}"),
                    answer(model, "PASS"),
                ]
            ),
            ledger=accounts,
        )
        if expected == "local":
            with pytest.raises(ValueError):
                generate(1, api)
        else:
            assert generate(1, api)[1] == expected
        assert api.transport.call_args_list[0].args[3]["response_format"] == {
            "type": "json_object"
        }


def test_no_generation_at_start(monkeypatch):
    monkeypatch.setattr(Budget, "generate", Mock(side_effect=AssertionError))
    assert preflight() == 30
    assert agents.previous(1, Mock()) == ()
    Budget.generate.assert_not_called()


def test_archive_gap():
    import io
    import zipfile

    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as archive:
        archive.writestr("teaching.json", '{"lesson":-1}')
    store = Mock()
    store.request.return_value = data.getvalue()
    with pytest.raises(ValueError, match="identity"):
        agents.previous(2, store)
    store.request.assert_called_once_with(
        "GET", "authenticated/mandarin-private/01.zip"
    )


def test_refuse_invalid_without_fallback(accounts):
    response = Mock(return_value=answer("writer", "{}"))
    with pytest.raises(ValueError, match="invalid"):
        generate(1, Budget(response, ledger=accounts))
    assert response.call_count == 2
