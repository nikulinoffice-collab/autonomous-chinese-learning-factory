"""Production step16 with offline, nonlinguistic markers."""
# ruff: noqa: F811 -- pytest injects the shared fixture by name.

import json
from copy import deepcopy

import pytest
from test_staged import (
    FAIL,
    PASS,
    Job,
    data,  # noqa: F401
    execute,
)

from acl_factory import gateway, staged, script_state


def job():
    j = Job()
    j.state["step16"] = True
    return j


def answers(data):
    return [
        ("writer", data[0]),
        ("first", {"dialogs": data[1]["dialogs"][:4]}),
        ("second", {"dialogs": data[1]["dialogs"][4:]}),
        ("grammar", data[2]),
        ("critic", PASS),
    ]


def test_five(data):
    j = job()
    sent = []
    execute(j, answers(data), 5, sent)
    assert [b["max_tokens"] for b in sent] == [800, 800, 800, 1000, 800]
    assert j.state_now["owners"]["dialogs"] == ["first", "second"]
    assert (
        j.state_now["verdict"] == "PASS"
        and j.state_now["body"]["dialogs"] == data[1]["dialogs"]
    )
    assert sum(x["tokens"] for x in j.state_now["cost"].values()) == 2500
    assert execute(j, [])[1] == "openrouter/free"


def test_recover_second(data):
    j = job()
    seq = answers(data)
    with pytest.raises(ValueError, match="capacity"):
        execute(j, seq[:2] + [("", 503)])
    assert j.state_now["next"] == "dialog2" and "CP03" in j.state_now["checkpoints"]
    for i in range(6):
        with pytest.raises(ValueError, match="capacity"):
            execute(j, [(f"bad{i}", {})], 3)
        assert j.state_now["body"]["words"] == data[0]["words"]
        assert (
            j.state_now["pending"]["dialogs"]["dialogs"][:4] == data[1]["dialogs"][:4]
        )
    assert "retry_at" in j.state_now
    with pytest.raises(ValueError, match="capacity"):
        execute(j, [])
    j.state_now["retry_at"] = 0
    j.state["work152"][0]["hash"] = staged.digest(j.state_now)
    execute(j, seq[2:])
    assert j.state_now["verdict"] == "PASS"


def test_independent(data):
    j = job()
    with pytest.raises(ValueError, match="capacity"):
        execute(j, answers(data)[:4] + [("first", PASS)])
    assert not j.state_now.get("verdict")
    execute(j, [("independent", PASS)], 1)
    assert j.state_now["reviewer"] == "independent"


def test_preserve_for_review(data):
    j = job()
    with pytest.raises(ValueError, match="capacity"):
        execute(j, [], 4)
    assert (
        j.state_now["attempt"] == 0 and j.state_now["wait_reason"] == "reserve_review"
    )


@pytest.mark.parametrize(
    "bad",
    [[], None, {"choices": [None]}, {"choices": {}}, {"choices": [{"message": None}]}],
)
def test_bad_response(bad, monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "stub")
    api = gateway.Budget(lambda *_: (200, bad, {}))
    api.lesson_mode = True
    with pytest.raises(gateway.Denied):
        api.generate("openrouter/free", "test", 800)


def test_one_lower(data):
    j = job()
    sent = []
    err = ("", (400, {"category": "limit"}))
    with pytest.raises(ValueError, match="capacity"):
        execute(j, [err, err], requests=sent)
    assert [b["max_tokens"] for b in sent] == [800, 384]
    assert j.state_now["profiles"]["words"]["holds"]
    with pytest.raises(ValueError, match="capacity"):
        execute(j, [])


def test_no_text():
    fields = script_state.metrics(
        {
            "choices": [
                {
                    "finish_reason": "stop",
                    "native_finish_reason": "SECRET",
                    "message": {"content": json.dumps({"rows": ["SECRET"]})},
                }
            ],
            "usage": {"completion_tokens_details": {"reasoning_tokens": 17}},
        }
    )
    assert (
        "SECRET" not in repr(fields)
        and fields["items"] == 1
        and fields["reasoning_tokens"] == 17
    )


def test_repair_dialog_only(data):
    j = job()
    issue = deepcopy(FAIL)
    issue["issues"][0].update(section="dialogs", index=6)
    with pytest.raises(ValueError, match="capacity"):
        execute(j, answers(data)[:4] + [("critic", issue)])
    assert j.state_now["next"] == "dialog2"
    execute(j, [("other", answers(data)[2][1]), ("critic", PASS)])
    assert j.state_now["body"]["grammar"] == data[2]["grammar"]


def test_migration(data):
    j = job()
    with pytest.raises(ValueError):
        execute(j, [answers(data)[0], ("", 503)])
    j.state_now.pop("schema16")
    j.state["work152"] = j.state["work152"][:1]
    j.state_now["version"] = script_state.PREDECESSOR
    j.state["work152"][0]["hash"] = staged.digest(j.state_now)
    execute(j, answers(data)[1:])
    assert j.state_now["body"]["words"] == data[0]["words"]
    assert j.state_now["migrated_from"]


def test_reasoning_rejection_across_routes():
    from types import SimpleNamespace

    from acl_factory import model_routing as routing

    routes = routing.Catalogue(["lab/a:free", "lab/b:free", "lab/c:free"])
    routes.params = {k: {"reasoning", "max_tokens"} for k in routes}
    routes.params[routes[0]] = {"max_tokens"}
    api = SimpleNamespace(
        split=True,
        free_ids=routes,
        blocked=set(),
        unavailable=set(),
        calls={},
        resources={"openrouter": {"ready": True, "cap": 10, "used": 0}},
        profile={},
        models={routing.OR: routes[1]},
        generate=lambda *args: "{}",
    )
    events = [{"role": "dialog1", "model": "c", "code": "400_reasoning", "ok": 0}]
    args = (api, [routing.OR], "dialog1", set(), events, set())
    assert routing.choose(*args)[1] == routes[0]
    api.unavailable.add(routes[0])
    route, key = routing.choose(*args)
    assert key == routes[1]
    routing.invoke(api, route, key, "test", "dialog1")
    assert not api.reasoning_supported


def test_contract_and_safe_shape(data):
    state = {"body": data[0], "split": True, "fix": {}, "fails": {}}
    prompt = script_state.prompt(state, {"goal": "test", "limit": 8})
    schema = json.loads(prompt[prompt.rindex("{") :])
    assert list(schema) == ["dialogs"] and len(schema["dialogs"]) == 4
    for value, expected in [
        (schema, "four_pairs"),
        ({"dialogs": [None] * 4}, "pair"),
        ({"dialogs": [["SECRET"]] * 18}, "row_count"),
        ({"other": ["SECRET"]}, "no_dialogs"),
        (dict(schema, extra="SECRET"), "extra_keys"),
    ]:
        fields = script_state.metrics(
            {"choices": [{"message": {"content": json.dumps(value)}}]}
        )
        assert fields["dialog_shape"] == expected and "SECRET" not in repr(fields)
