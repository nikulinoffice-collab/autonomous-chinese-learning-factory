"""No inference or external HTTP needed."""

import time
from types import SimpleNamespace

import pytest

from acl_factory import free_routes as f
from acl_factory import gateway, lesson_budget
from acl_factory import routing152 as routing
from acl_factory.agents import identity


@pytest.mark.parametrize(
    "source",
    [
        "openrouter_free_tier_per_minute",
        "openrouter_free_tier_per_day",
        "upstream_provider_shared_pool",
        "unrecognized",
    ],
)
def test_error_signals(source, monkeypatch):
    monkeypatch.setattr(time, "time", lambda: 1800000000)
    detail = {
        "error": {
            "message": "SECRET",
            "metadata": {
                "raw": "SECRET",
                "limit_source": source,
                "headers": {
                    "X-RateLimit-Limit": "50",
                    "X-RateLimit-Reset": "1800000900000",
                    "X-RateLimit-Remaining": "0",
                },
            },
        }
    }
    info = f.rate(detail, {"Retry-After": "120"})
    assert (
        info["reset_seconds"] == 900
        and info["rate_left"] == 0
        and info["rate_limit"] == 50
    )
    assert info["limit_source"] == ("unknown" if source == "unrecognized" else source)
    assert "SECRET" not in repr(info)


def test_key_probe(monkeypatch, capsys):
    monkeypatch.setenv("OPENROUTER_API_KEY", "SECRET")
    monkeypatch.setattr(
        f,
        "get_metadata",
        lambda *_: (
            200,
            {
                "data": {
                    "label": "SECRET",
                    "free_model_daily_requests": {
                        "limit": 50,
                        "used": 50,
                        "remaining": 0,
                    },
                }
            },
        ),
    )
    api = gateway.Budget(ledger=lesson_budget.RemoteLedger())
    api.resources = {
        "openrouter": {"enabled": True, "ready": True, "cap": 40, "used": 2}
    }
    assert not f.prepare(api, [f.OR], gateway.ROUTES)
    assert api.probes["openrouter"]["remaining"] == 0 and api.calls == {}
    assert "SECRET" not in capsys.readouterr().out


@pytest.mark.parametrize("status", [401, 403, 429, 0])
def test_preflight_rejects(monkeypatch, status):
    monkeypatch.setattr(f, "probe", lambda *_: {"status": status})
    api = gateway.Budget(ledger=lesson_budget.RemoteLedger())
    api.resources = {
        "cloudflare": {"enabled": True, "ready": True, "cap": 4, "used": 0}
    }
    assert not f.prepare(api, [f.CF], gateway.ROUTES)


def test_held_reasoning():
    row = {
        "role": "dialog1",
        "model": "a",
        "sent": True,
        "epoch": int(time.time()),
        "reasoning_tokens": 800,
        "code": "length",
        "chars": 0,
    }
    assert f.weight([row, row], "dialog2", "a", "openrouter") is None
    assert f.weight([row], "dialog2", "a", "openrouter") < f.weight(
        [], "dialog2", "b", "openrouter"
    )
    assert f.weight([row, row], "dialog2", "a", "cloudflare") == 50


def test_rejection_not_quality():
    row = {"role": "dialog1", "model": "a", "sent": True, "code": "quota"}
    assert f.weight([row, row], "dialog2", "a", "openrouter") < f.weight(
        [dict(row, code="valid", ok=1)], "dialog2", "a", "openrouter"
    )
    assert f.weight([dict(row, sent=False)], "dialog2", "a", "openrouter") == 50


def test_independent_route(monkeypatch):
    api = gateway.Budget(ledger=lesson_budget.RemoteLedger())
    monkeypatch.setattr(f, "probe", lambda *_: {"status": 200, "listed": True})
    api.resources = {
        p: {"enabled": True, "ready": True, "cap": 4, "used": 0}
        for p in ("cloudflare", "openrouter")
    }
    api.unavailable = set()
    api.rate_state = {"openrouter": 2}
    api.free_ids = ["demo/model:free"]
    pool = f.prepare(api, [f.OR, f.CF], gateway.ROUTES)
    assert routing.choose(api, pool, "dialog2", set(), [], set())[0] == f.CF
    assert (
        routing.choose(api, pool, "review", {identity(f.CF_MODEL)}, [], set())[0]
        == f.OR
    )


def test_cloudflare_body(monkeypatch):
    monkeypatch.setenv("CLOUDFLARE_ACCOUNT_ID", "a" * 32)
    monkeypatch.setenv("CLOUDFLARE_API_TOKEN", "stub")
    l = lesson_budget.RemoteLedger()
    l.request = lambda **kw: (
        "ok" if "wait" in kw else "00000000-0000-0000-0000-000000000001"
    )

    def tx(host, path, token, body):
        assert host == "api.cloudflare.com" and path.endswith("/ai/v1/chat/completions")
        assert (
            body["model"] == f.CF_MODEL
            and not body["chat_template_kwargs"]["enable_thinking"]
        )
        return 200, {
            "model": f.CF_MODEL,
            "choices": [{"message": {"content": "{}"}, "finish_reason": "stop"}],
        }

    api = gateway.Budget(tx, ledger=l)
    api.lesson_mode = api.v161 = api.smart = True
    api.rate_state = {}
    api.probes = {"cloudflare": {"listed": True}}
    assert api.generate(f.CF, "x", 800) == "{}"


def test_rejection_observed(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "stub")
    ledger = lesson_budget.RemoteLedger()
    log = []

    def ticket(**kw):
        log.append(kw)
        return "ok" if "wait" in kw else "00000000-0000-0000-0000-000000000001"

    ledger.request = ticket
    api = gateway.Budget(
        lambda *_: (
            429,
            {"error": {"metadata": {"limit_source": "upstream_provider_shared_pool"}}},
            {},
        ),
        ledger=ledger,
    )
    api.rate_state = {}
    api.lesson_mode = api.v161 = True
    api.direct_free = "demo/model:free"
    api.free_ids = [api.direct_free]
    with pytest.raises(gateway.Denied):
        api.generate(f.OR, "x", 800)
    assert (
        api.scope == "model"
        and log[1]["status"] == 429
        and api.calls["openrouter"] == 1
    )


@pytest.mark.parametrize(
    "status,sent,kind",
    [
        (429, True, "rejected"),
        (200, True, "response"),
        (None, False, "local"),
        (None, True, "uncertain"),
    ],
)
def test_account(status, sent, kind):
    event = {"sent": sent, "http_status": status}
    f.account(event, SimpleNamespace(probes={}), "openrouter")
    assert event["accounting"] == kind


def test_catalogue_probes(monkeypatch):
    monkeypatch.setenv("CLOUDFLARE_ACCOUNT_ID", "a" * 32)
    monkeypatch.setenv("CLOUDFLARE_API_TOKEN", "stub")
    monkeypatch.setenv("GROQ_API_KEY", "stub")

    def get(host, path, _):
        if host == "api.cloudflare.com":
            assert "/ai/models/search?" in path
            return 200, {"success": True, "result": [{"name": f.CF_MODEL}]}
        assert host == "api.groq.com" and path.endswith("/models")
        return 200, {"data": [{"id": f.GROQ}]}

    monkeypatch.setattr(f, "get_metadata", get)
    assert f.probe("groq")["listed"] and f.probe("cloudflare")["listed"]


def test_rejected_does_not_get_credit_for_earlier_rows():
    e = {"model": "demo", "sent": True, "role": "dialog2", "code": "quota"}
    assert f.weight([e], "dialog2", "demo", "openrouter") == f.weight(
        [{**e, "preserved_rows": 3}], "dialog2", "demo", "openrouter"
    )


def test_shape_retry_once():
    e = {"sent": True, "role": "grammar", "model": "a", "code": "schema", "epoch": 1000}
    assert f.retry_grammar([e], {"a"}, 1599) == {"a"}
    assert f.retry_grammar([e], {"a", "b"}, 1600) == {"b"}
    assert f.retry_grammar([e, e], {"a"}, 2200) == {"a"}
    assert f.retry_grammar([{**e, "role": "review"}], {"a"}, 2200) == {"a"}


def test_schema_never_counts_as_useful():
    e = {
        "sent": True,
        "role": "grammar",
        "model": "a",
        "code": "schema",
        "chars": 332,
        "http_status": 200,
        "useful": 1,
        "provider": "cloudflare",
    }
    old = f.weight([e], "grammar", "a", "cloudflare")
    f.account(e, SimpleNamespace(probes={}), "cloudflare")
    assert e["useful"] == 0 and e["accounting"] == "response"
    assert f.useful_result({**e, "code": "valid"}) == 1
    assert f.useful_result({**e, "code": "rejected", "role": "review", "ok": 1}) == 1
    assert old == f.weight(
        [{**e, "useful": 0, "provider": "cloudflare"}], "grammar", "a", "cloudflare"
    )
