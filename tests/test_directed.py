from dataclasses import replace
from unittest.mock import Mock
from uuid import uuid4

import pytest

from acl_factory import agents
from acl_factory.directed import fit, key
from acl_factory.gateway import Budget, Denied
from acl_factory.lesson_budget import RemoteLedger
from acl_factory.lesson_v2 import ENDS, lesson_script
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


def test_price(accounts):
    def respond(host, path, token, body):
        assert body["provider"]["max_price"] == {"prompt": 0, "completion": 0}
        return answer(body["model"], "{}")

    api = Budget(transport=respond, ledger=accounts)
    api.lesson_mode = True
    assert api.generate("openrouter/free", "abc", 10) == "{}"
    assert accounts.request.call_count == 2  # reserved before, reported after
    with pytest.raises(Denied, match="not_free"):
        api.generate("cf/gpt-oss-20b", "abc", 10)


def test_no_request_without_a_reservation(accounts):
    for reason in ("quota", "disabled", "broken"):
        accounts.request.side_effect = None
        accounts.request.return_value = reason
        api = Budget(transport=Mock(), ledger=accounts)
        with pytest.raises(Denied):
            api.generate("openrouter/free", "abc", 10)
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


def test_no_generation_at_start(monkeypatch):
    monkeypatch.setattr(Budget, "generate", Mock(side_effect=AssertionError))
    assert preflight() == 30
    Budget.generate.assert_not_called()
