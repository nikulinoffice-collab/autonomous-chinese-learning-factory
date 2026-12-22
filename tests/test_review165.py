"""No inference. Use only synthetic fixtures or provider metadata stubs."""

# ruff: noqa: F811
import json
from types import SimpleNamespace

import pytest
from test_staged import PASS, data  # noqa: F401
from test_step16 import answers
from test_step161 import job
from test_step163 import run

from acl_factory import free_routes as f
from acl_factory import (
    gateway,
    lesson_budget,
    script_review,
    staged,
)
from acl_factory import model_routing as routing


def test_groq_metadata(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "stub")
    monkeypatch.setattr(
        f,
        "get_metadata",
        lambda *_: (
            200,
            {
                "data": [
                    {"id": f.REVIEWERS[0]},
                    {"id": f.REVIEWERS[1], "active": False},
                    {"id": "paid"},
                ]
            },
        ),
    )
    info = f.probe("groq")
    assert not info["listed"] and info["reviewers"] == [f.REVIEWERS[0]]


def api_for(provider):
    return SimpleNamespace(
        smart=True,
        resources={provider: {"ready": True}},
        blocked=set(),
        calls={},
        unavailable=set(),
        rate_state={},
        profile={},
    )


def test_independent():
    a = api_for("groq")
    a.probes = {"groq": {"listed": True, "reviewers": [*f.REVIEWERS, "fake"]}}
    authors = {"gptoss20b"}

    def choose():
        return routing.choose(a, [f.GROQ], "review", authors, [], set())

    assert choose() == (f.GROQ, f.REVIEWERS[0])
    authors.add("qwen3827b")
    assert choose() == (f.GROQ, f.REVIEWERS[1])
    authors.add("gptoss120b")
    assert choose() is None


@pytest.mark.parametrize(
    "target,effort,budget",
    [(f.REVIEWERS[0], "none", 480), (f.REVIEWERS[1], "low", 1200)],
)
def test_request(monkeypatch, target, effort, budget):
    monkeypatch.setenv("GROQ_API_KEY", "stub")
    ledger = lesson_budget.RemoteLedger()
    ledger.request = lambda **kw: (
        "ok" if "wait" in kw else "00000000-0000-0000-0000-000000000001"
    )
    actual = target

    def tx(host, path, key, body):
        assert (
            body["model"] == target
            and body["reasoning_effort"] == effort
            and body["max_tokens"] == budget
        )
        return 200, {
            "model": actual,
            "choices": [{"finish_reason": "stop", "message": {"content": "{}"}}],
        }

    a = gateway.Budget(tx, ledger=ledger)
    a.smart = a.lesson_mode = a.v161 = True
    a.profile = {}
    a.rate_state = {}
    a.probes = {"groq": {"reviewers": [target]}}
    a.unavailable = set()
    routing.invoke(a, f.GROQ, target, "test", "review")
    actual = f.GROQ
    with pytest.raises(gateway.Denied, match="model mismatch"):
        routing.invoke(a, f.GROQ, target, "test", "review")
    with pytest.raises(gateway.Denied, match="not_free"):
        routing.invoke(a, f.GROQ, "other", "test", "review")


def test_free_text_only():
    a = api_for("openrouter")
    row = {
        "id": "stub/a:free",
        "pricing": {"prompt": 0, "completion": 0},
        "architecture": {"output_modalities": ["text"]},
        "supported_parameters": ["max_tokens"],
    }
    a.free_ids = routing.catalogue(
        [row, row | {"id": "stub/b:free", "pricing": {"prompt": 1, "completion": 0}}]
    )
    assert routing.choose(a, [routing.OR], "review", set(), [], set()) == (
        routing.OR,
        row["id"],
    )
    assert routing.choose(a, [routing.OR], "words", set(), [], set()) is None


def test_scope(monkeypatch):
    monkeypatch.setattr(f.time, "time", lambda: 1000)
    e = {
        "sent": True,
        "model": "x",
        "role": "review",
        "code": "quota",
        "scope": "model",
        "epoch": 900,
        "provider": "openrouter",
    }
    assert f.weight([e, e], "review", "x", "openrouter") is None
    assert f.weight([e, e], "review", "x", "groq") is not None
    assert (
        f.weight(
            [e, e, e | {"code": "pass", "http_status": 200}],
            "review",
            "x",
            "openrouter",
        )
        is not None
    )


def test_compact():
    def parse(row):
        return staged.verdict(
            script_review.expand(json.dumps({"verdict": "FAIL", "issues": [row]})),
            {"dialogs": [1]},
        )

    assert parse(["dialogs", 0, "P1", "tone"])["dialogs"][0][3] == "tone"
    for row in [
        ["dialogs", 1, "P1", "tone"],
        ["dialogs", 0, "P1", "command"],
        [],
        ["dialogs", 0, "P3", "tone"],
    ]:
        with pytest.raises(ValueError):
            parse(row)


def test_scope_restart(data, monkeypatch):
    monkeypatch.setattr(script_review, "SIMPLE_BYTES", 1)
    j = job()
    sent = []
    with pytest.raises(ValueError, match="capacity"):
        run(j, [x[1] for x in answers(data)], monkeypatch, sent)
    assert (
        "CP08" not in j.state_now["checkpoints"]
        and len(j.state_now["review165"]["passed"]) == 1
    )
    run(j, [PASS], monkeypatch, sent)
    assert (
        len(j.state_now["review165"]["passed"]) == 2
        and j.state_now["verdict"] == "PASS"
    )
    assert "consistency" in sent[-1]["messages"][0]["content"]


@pytest.mark.parametrize("error", [TimeoutError, ConnectionResetError])
def test_groq_network_failure_is_denied(monkeypatch, error):
    monkeypatch.setenv("GROQ_API_KEY", "stub")

    def tx(*args):
        raise error

    a = gateway.Budget(tx)
    a.smart = True
    a.role = "writer"
    a.profile = {}
    with pytest.raises(gateway.Denied, match="transport_or_schema"):
        a.generate(f.GROQ, "test", 100)
    assert a.http_status is None
