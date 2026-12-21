"""Offline regression suite with existing synthetic markers only."""

# ruff: noqa: F811
import json
from copy import deepcopy

import pytest
from test_staged import FAIL, PASS, Job, data, execute  # noqa: F401
from test_step16 import answers

from acl_factory import (
    gateway,
    lesson_budget,
    staged,
)
from acl_factory import model_routing as routing
from acl_factory import dialogue_generation as policy


def job():
    j = Job()
    j.state.update(step16=True, gate={"policy": 161, "partial": True})
    return j


def invalid(data, positions):
    rows = deepcopy(data[1]["dialogs"][4:])
    for i in positions:
        rows[i] = data[1]["dialogs"][i]
    return ("broken", {"dialogs": rows})


@pytest.mark.parametrize("positions", [[1], [1, 2], [0, 1, 2, 3]])
def test_row_resume(data, positions, monkeypatch):
    j = job()
    seq = answers(data)
    with pytest.raises(ValueError, match="capacity"):
        execute(j, seq[:2] + [("", 503)], 5)
    with pytest.raises(ValueError, match="capacity"):
        execute(j, [invalid(data, positions)], 2)
    s = j.state_now
    assert s["next"] == "dialog2" and s["dialogue_ok"] == 0
    assert s["progress"]["dialog2"].count("LOCAL_VALID") == 4 - len(positions)
    assert s["progress"]["dialog2"].count("NEEDS_REPAIR") == len(positions)
    assert j.state["performance"][-1]["error_codes"] == ["DUPLICATE_PREVIOUS"]
    req = []
    with pytest.raises(ValueError, match="capacity"):
        execute(
            j,
            [("fixed", {"dialogs": [data[1]["dialogs"][4 + i] for i in positions]})],
            2,
            req,
        )
    assert req[0]["max_tokens"] == {1: 400, 2: 600, 4: 800}[len(positions)]
    assert s["body"]["words"] == data[0]["words"]
    assert j.state_now["body"]["dialogs"] == data[1]["dialogs"]
    if len(positions) < 4:
        assert set(j.state_now["owners"]["dialogs"]) == {"first", "broken", "fixed"}
        with pytest.raises(ValueError, match="capacity"):
            execute(j, [seq[3], ("broken", PASS)], 2)
        assert not j.state_now.get("verdict")
        now = staged.time.time()
        monkeypatch.setattr(staged.time, "time", lambda: now + 3700)
        execute(j, [seq[4]], 1)
    else:
        execute(j, seq[3:], 2)
    assert (
        j.state_now["verdict"] == "PASS"
        and j.state_now["progress"]["dialog2"] == ["APPROVED"] * 4
    )


def test_reviewer_repair(data):
    j = job()
    fail = deepcopy(FAIL)
    fail["issues"][0].update(section="dialogs", index=6, required_action="SECRET")
    with pytest.raises(ValueError, match="capacity"):
        execute(j, answers(data)[:4] + [("critic", fail)])
    assert j.state_now["progress"]["dialog2"].count("LOCAL_VALID") == 3
    req = []
    execute(
        j,
        [("fix", {"dialogs": [data[1]["dialogs"][6]]}), ("critic", PASS)],
        requests=req,
    )
    assert "SECRET" not in repr(req) and req[0]["max_tokens"] == 400
    assert j.state_now["verdict"] == "PASS"


def test_full(data):
    j = job()
    execute(j, answers(data), 5)
    assert j.state_now["verdict"] == "PASS"
    assert j.state_now["progress"]["dialog1"] == ["APPROVED"] * 4
    assert execute(j, [])[1] == "openrouter/free"


def test_partial_budget(data):
    j = job()
    with pytest.raises(ValueError, match="capacity"):
        execute(j, answers(data)[:2] + [("", 503)], 5)
    with pytest.raises(ValueError, match="capacity"):
        execute(j, [], 1)
    assert j.state_now["wait_reason"] == "reserve_review"
    execute(j, answers(data)[2:], 3)


def test_partial_json(data):
    j = job()
    prefix = json.dumps({"dialogs": data[1]["dialogs"][4:6]})[:-2] + ',["'
    with pytest.raises(ValueError, match="capacity"):
        execute(j, answers(data)[:2] + [("", 503)], 5)
    with pytest.raises(ValueError, match="capacity"):
        execute(
            j,
            [
                (
                    "",
                    (
                        200,
                        {
                            "model": "trunc",
                            "choices": [
                                {
                                    "finish_reason": "length",
                                    "message": {"content": prefix},
                                }
                            ],
                        },
                    ),
                )
            ],
            2,
        )
    assert j.state_now["progress"]["dialog2"].count("LOCAL_VALID") == 2
    execute(j, [("other", {"dialogs": data[1]["dialogs"][6:]})] + answers(data)[3:])
    assert "trunc" in j.state_now["owners"]["dialogs"]


@pytest.mark.parametrize(
    "raw",
    [
        "{}",
        '{"dialogs":[["x","y"]]}',
        '{"dialogs":[["x","y"],null,',
        '{"wrong": [',
        None,
        "z" * 5001,
    ],
)
def test_bad_fragment(raw):
    assert not policy.prefix(raw, 4)


def test_quota(data):
    j = job()
    with pytest.raises(ValueError, match="capacity"):
        execute(j, [("", 429)])
    e = j.state["performance"][-1]
    assert (
        e["scope"] == "provider"
        and not e["issues"]
        and e["sent"]
        and e["http_status"] == 429
    )
    assert j.state_now["rate_state"]["openrouter"] == 1


def test_throttle():
    state = {}
    for seconds in (300, 900, 2700, 7200, 21600):
        assert seconds <= lesson_budget.throttle(state, "x", 429, {}) <= seconds + 30
    assert lesson_budget.throttle(state, "y", 429, {"Retry-After": "9999"}) == 9999
    lesson_budget.throttle(state, "x", 200, {})
    assert "x" not in state and "y" in state
    assert gateway.scope429({"error": {"metadata": {"scope": "model"}}}) == "model"
    assert gateway.scope429({}) == "provider"


def test_zero(data):
    j = job()
    for _ in range(2):
        with pytest.raises(ValueError, match="capacity"):
            execute(
                j,
                [
                    (
                        "",
                        (
                            200,
                            {
                                "model": "z",
                                "choices": [
                                    {
                                        "finish_reason": "length",
                                        "message": {"content": ""},
                                    }
                                ],
                                "usage": {
                                    "completion_tokens_details": {
                                        "reasoning_tokens": 800
                                    }
                                },
                            },
                        ),
                    )
                ],
                5,
            )
    p = j.state_now["profiles"]["words"]
    assert p["routes"][routing.OR]["level"] == 0 and routing.OR in p["holds"]


def test_local_does_not_change_quality():
    assert policy.quality([], "x", "y") == policy.quality(
        [{"role": "x", "model": "y", "sent": False, "code": "local_quota"}], "x", "y"
    )


def test_coverage(data):
    j = job()
    with pytest.raises(ValueError, match="capacity"):
        execute(j, answers(data)[:2] + [("", 503)], 5)
    s = deepcopy(j.state_now)
    s["body"]["words"] = [[r[0], "x"] for r in data[1]["dialogs"][:4]]
    assert "Coverage complete" in policy.prompt(s, {"limit": 8, "goal": "x"})


def test_draft_upgrade(data):
    j = job()
    j.state["gate"] = {}
    with pytest.raises(ValueError, match="capacity"):
        execute(j, answers(data)[:2] + [("", 503)], 5)
    j.state_now["version"] = "previous"
    j.state["work152"][0]["hash"] = staged.digest(j.state_now)
    j.state["gate"] = {"policy": 161, "partial": True}
    execute(j, answers(data)[2:], 3)
    assert j.state_now["verdict"] == "PASS"


def test_budget_does_not_bleed(data, monkeypatch):
    j = job()
    j.state["performance"] = [{"role": "words", "model": "old", "code": "schema"}]
    monkeypatch.setattr(routing, "fetch_free", lambda: ["lab/b:free", "lab/a:free"])
    req = []
    with pytest.raises(ValueError, match="capacity"):
        execute(
            j,
            [
                (
                    "",
                    (
                        200,
                        {
                            "model": "lab/b:free",
                            "choices": [
                                {"finish_reason": "length", "message": {"content": "{"}}
                            ],
                        },
                    ),
                ),
                ("", 429),
            ],
            requests=req,
        )
    assert req[0]["model"] != req[1]["model"]
    assert [b["max_tokens"] for b in req] == [800, 800]
    assert j.state_now["profiles"]["words"]["routes"][req[0]["model"]]["level"] == 1


def test_blocked_before_transport(data, monkeypatch):
    j = job()

    def deny(*args):
        raise gateway.Denied("quota")

    monkeypatch.setattr(gateway.Budget, "generate", deny)
    with pytest.raises(ValueError, match="capacity"):
        execute(j, [])
    e = j.state["performance"][-1]
    assert not e["sent"] and e["code"] == "local_quota"
    assert j.state_now["cost"]["words"]["calls"] == 0


def test_network_reservation_kept(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "stub")
    ledger = lesson_budget.RemoteLedger()
    calls = []

    def ticket(**kwargs):
        calls.append(kwargs)
        return "00000000-0000-0000-0000-000000000001"

    ledger.request = ticket

    def timeout(*_args):
        raise TimeoutError

    api = gateway.Budget(timeout, ledger=ledger)
    api.lesson_mode = True
    with pytest.raises(gateway.Denied, match="transport_or_schema"):
        api.generate(routing.OR, "x", 800)
    assert (
        len(calls) == 1
        and api.calls["openrouter"] == 1
        and ledger.pending["openrouter"]
    )


def test_429_wait_propagates(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "stub")
    ledger = lesson_budget.RemoteLedger()
    waits = []

    def ticket(**kwargs):
        if "wait" in kwargs:
            waits.append(kwargs["wait"])
            return "ok"
        return "00000000-0000-0000-0000-000000000001"

    ledger.request = ticket
    api = gateway.Budget(lambda *_: (429, {}, {"Retry-After": "9000"}), ledger=ledger)
    api.lesson_mode = api.v161 = True
    api.rate_state = {}
    with pytest.raises(gateway.Denied, match="quota"):
        api.generate(routing.OR, "x", 800)
    assert waits == [9000]


def test_cross_provider(data, monkeypatch):
    from acl_factory import course_engine

    monkeypatch.setenv("ZAI_API_KEY", "stub")
    j = job()
    with pytest.raises(ValueError, match="capacity"):
        execute(j, answers(data)[:4] + [("", 503)])
    sent = []

    def tx(host, *_):
        sent.append(host)
        if len(sent) == 1:
            return 429, {}
        return 200, {
            "model": "critic",
            "choices": [
                {"finish_reason": "stop", "message": {"content": json.dumps(PASS)}}
            ],
        }

    api = gateway.Budget(tx)
    api.job = j
    api.history = {}
    api.verified = []
    api.correction = None
    api.version = "test"
    api.course_plan = course_engine.prepare([], {})[0] | {"policy": 152}
    api.resources = {
        p: {"ready": True, "used": 0, "cap": 7} for p in ("openrouter", "zai")
    }
    api.lesson_mode = True
    staged.produce(2, api, (), [routing.OR, "glm-4.7-flash"])
    assert sent == ["api.z.ai", "openrouter.ai"] and j.state_now["verdict"] == "PASS"
