"""Production step16 with offline, nonlinguistic markers."""

import json
import pytest
from test_staged import Job, data, execute, PASS, FAIL  # noqa: F401
from acl_factory import staged, gateway, step16
from copy import deepcopy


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
    fields = step16.metrics(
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
    j.state_now["version"] = step16.PREDECESSOR
    j.state["work152"][0]["hash"] = staged.digest(j.state_now)
    execute(j, answers(data)[1:])
    assert j.state_now["body"]["words"] == data[0]["words"]
    assert j.state_now["migrated_from"]
