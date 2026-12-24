"""Offline markers, never actual lesson content."""

import json
from copy import deepcopy
from types import SimpleNamespace

import pytest

from acl_factory import agents as a
from acl_factory import course_engine as ce
from acl_factory import gateway, memory
from acl_factory import model_routing as routing
from acl_factory import staged as s

PASS = {"verdict": "PASS", "issues": []}
FAIL = {
    "verdict": "FAIL",
    "issues": [
        {
            "section": "homework",
            "index": None,
            "severity": "P1",
            "reason": "x",
            "required_action": "y",
        }
    ],
}


class Job:
    def __init__(self):
        self.n = 2
        self.state = {"work152": [], "performance": [], "step16": True, "gate": {"policy": 161, "partial": True}}
        self.marks = []

    def mark(self, x):
        self.marks.append(x)

    def call(self, op, number, value, event):
        assert op == "checkpoint152" and number == self.n
        assert value["hash"] == s.digest(value["data"])
        self.state["work152"] = [deepcopy(value), *self.state["work152"][:1]]
        if event:
            self.state["performance"].append(event)
        return {"saved": True}

    @property
    def state_now(self):
        return self.state["work152"][0]["data"]


@pytest.fixture
def data(monkeypatch, markers, ordinary):
    def norm(z, l, h):
        if not isinstance(z, str) or not l <= len(z) <= h:
            raise ValueError("length")
        return z

    monkeypatch.setattr(a, "normalize_hanzi", norm)
    monkeypatch.setattr(a, "reading", lambda z: " ".join("x" for _ in z))
    monkeypatch.setattr("acl_factory.art.register", lambda *_: None)
    monkeypatch.setattr("acl_factory.art.wrap", lambda *_: None)
    # Letters are not a conversation. tests/test_story.py covers these rules.
    monkeypatch.setattr("acl_factory.story.scene", lambda *_: {})
    monkeypatch.setattr("acl_factory.story.full_sentence", lambda z: True)
    monkeypatch.setattr("acl_factory.story.polish", lambda z, english: english)
    monkeypatch.setattr(routing, "fetch_free", lambda: [f"test/{x}:free" for x in "abcdef"])
    monkeypatch.setenv("OPENROUTER_API_KEY", "stub")
    for k in ("GROQ_API_KEY", "ZAI_API_KEY", "CLOUDFLARE_API_TOKEN"):
        monkeypatch.delenv(k, raising=False)
    d = memory.payload(markers)
    d.update(scene="Alpha Marker", grammar="X X X X", homework="X X X")
    for i, r in enumerate(d["dialogs"] + d["examples"]):
        r[0] = chr(65 + i % 8) + chr(97 + i)
    return [{k: d[k] for k in keys} for keys in s.FIELDS.values()]


def answers(data):
    """The five answers of a lesson: words, two talks, grammar, review. The names only help to read a test."""
    return [
        ("writer", data[0]),
        ("first", {"dialogs": data[1]["dialogs"][:4]}),
        ("second", {"dialogs": data[1]["dialogs"][4:]}),
        ("grammar", data[2]),
        ("critic", PASS),
    ]


def execute(job, answers, left=12, requests=None):
    def tx(host, path, token, body):
        assert host == "openrouter.ai" and body["provider"]["max_price"] == {
            "prompt": 0,
            "completion": 0,
        }
        assert body["model"].endswith(":free")
        if requests is not None:
            requests.append(body)
        _, raw = answers.pop(0)
        if isinstance(raw, tuple):
            if "model" in raw[1]:
                raw[1]["model"] = body["model"]
            return raw
        if type(raw) == int:
            return raw, {}
        text = raw if isinstance(raw, str) else json.dumps(raw)
        return 200, {
            "model": body["model"],
            "choices": [{"finish_reason": "stop", "message": {"content": text}}],
            "usage": {"total_tokens": 500},
        }

    api = gateway.Budget(tx)
    api.job = job
    api.version = "test"
    api.history = {}
    api.verified = []
    api.correction = None
    api.course_plan = ce.prepare([], {})[0] | {"policy": 152}
    api.resources = {"openrouter": {"ready": True, "used": 12 - left, "cap": 12}}
    return a.generate(job.n, api, ())


def later(job):
    """The waiting time is over."""
    job.state_now["retry_at"] = 0
    job.state["work152"][0]["hash"] = s.digest(job.state_now)


def test_complete_and_resume(data):
    j = Job()
    result = execute(j, answers(data), 5)
    assert result[2][-1] == "reviewed by test/" + j.state_now["reviewer"] + ":free"
    assert j.state_now["progress"]["dialog1"] == ["APPROVED"] * 4
    assert memory.payload(result[0]) == j.state_now["body"]
    assert j.state_now["stage"] == "CP08"
    assert execute(j, [])[0] == result[0]


def test_nine_and_natural(data):
    p = ce.prepare([], {})[0]
    obj = {k: v for d in data for k, v in d.items()}
    old = deepcopy(obj)
    obj["dialogs"] = [obj["words"][0]] * 8
    _, errors = s.normalize(obj, p, (), {"C"})
    assert "words[2]" in errors and len(errors) >= 8
    old["dialogs"][0] = old["words"][0]
    s.validate_complete(old, p, (), {})


def test_independent_repair(data):
    j = Job()
    with pytest.raises(ValueError, match="capacity"):
        execute(j, answers(data)[:4] + [("reviewer", FAIL)])
    assert j.state_now["next"] == "grammar"
    left = [("replacement", {"homework": data[2]["homework"]}), ("independent", PASS)]
    execute(j, left)
    assert not left and j.state_now["reviewer"] not in {m for v in j.state_now["owners"].values() for m in v}


def test_bad_json_and_partial(data):
    j = Job()
    first = deepcopy(data[1]["dialogs"][:4])
    first[1] = []
    with pytest.raises(ValueError, match="capacity"):
        execute(j, [("bad", "{"), ("author", data[0]), ("other", {"dialogs": first}), ("", 503)])
    assert j.state_now["next"] == "dialog1" and j.state_now["progress"]["dialog1"].count("LOCAL_VALID") == 3
    execute(j, [("fixed", {"dialogs": [data[1]["dialogs"][1]]}), *answers(data)[2:]])
    assert j.state_now["body"]["dialogs"] == data[1]["dialogs"]


def test_corrupt_latest(data):
    j = Job()
    with pytest.raises(ValueError):
        execute(j, [("author", data[0]), ("", {}), ("", 429)])
    j.state_now["body"]["scene"] = "corrupt"
    execute(j, answers(data)[1:])
    assert j.state_now["body"]["scene"] == data[0]["scene"]


@pytest.mark.parametrize(
    "bad",
    [
        "PASS",
        "{}",
        "[]",
        '{"verdict":"PASS","issues":[]} trailing',
        json.dumps(FAIL | {"verdict": "PASS"}),
        json.dumps(PASS | {"verdict": "FAIL"}),
    ],
)
def test_fail_closed(bad):
    with pytest.raises(ValueError):
        s.verdict(bad, {})


@pytest.mark.parametrize("status", [402, 429, 503])
def test_retry_provider(status, data):
    j = Job()
    with pytest.raises(ValueError, match="capacity"):
        execute(j, [("a", status)])
    assert j.state_now["stage"] == "waiting"
    later(j)
    execute(j, answers(data))


def test_free_only():
    row = {
        "id": "test/alpha:free",
        "pricing": {"prompt": "0", "completion": "0"},
        "architecture": {"output_modalities": ["text"]},
        "supported_parameters": ["response_format"],
    }
    assert routing.catalogue(
        [
            row,
            row | {"id": "test/paid"},
            row | {"pricing": {"prompt": "0", "completion": "1"}, "id": "test/no:free"},
        ]
    ) == [row["id"]]


def test_year(data, monkeypatch):
    # Only model dispatch/validation/recovery. Three preverified synthetic IDs.
    reserve = [-2, -1, 0]
    released = set()
    made = 0
    calls = 0
    for day in range(1, 366):
        if day % 37 == 0:
            with pytest.raises(ValueError):
                execute(Job(), [("offline", 503)])
            calls += 1
        else:
            while len(reserve) < 3 + int(day % 4 == 0):
                j = Job()
                if day % 9 == 0:
                    with pytest.raises(ValueError):
                        execute(j, [("writer", data[0]), ("", 429)])
                    calls += 2
                    later(j)
                start = 1 if j.state["work152"] else 0
                execute(j, answers(data)[start:])
                assert j.state_now["verdict"] == "PASS"
                calls += 5 - start
                made += 1
                reserve.append(made)
                assert len(reserve) <= 5
        n = reserve.pop(0)
        assert n not in released
        released.add(n)
    assert len(released) == 365 and calls < 365 * 12
    print("365 days", len(released), made, calls, len(reserve))


def test_review_multiple_sections(data):
    body = {k: v for part in data for k, v in part.items()}
    issue = FAIL["issues"][0]
    report = {
        "verdict": "FAIL",
        "issues": [issue, issue | {"section": "dialogs", "index": 4, "severity": "P0"}],
    }
    assert set(s.verdict(json.dumps(report), body)) == {"grammar", "dialogs"}
    assert not s.verdict(
        json.dumps({"verdict": "PASS", "issues": [issue | {"severity": "P3"}]}), body
    )
    with pytest.raises(ValueError):
        s.verdict(
            json.dumps(
                {
                    "verdict": "FAIL",
                    "issues": [issue | {"section": "dialogs", "index": 8}],
                }
            ),
            body,
        )


def test_new_words_do_not_throw_the_talks_away(data):
    j = Job()
    problem = deepcopy(FAIL)
    problem["issues"][0].update(section="words", index=0)
    with pytest.raises(ValueError, match="capacity"):
        execute(j, answers(data)[:4] + [("critic", problem)])
    assert j.state_now["next"] == "words"
    execute(j, [("new", {"words": [data[0]["words"][0]]}), ("independent", PASS)])
    assert j.state_now["body"]["dialogs"] == data[1]["dialogs"]


def test_production_entry(data, monkeypatch):
    j = Job()
    j.history = []
    j.n = 1
    j.state.update(
        draft=None, resources={"openrouter": {"ready": True, "used": 0, "cap": 12}}
    )
    original = j.call

    def call(op, **kwargs):
        if op == "approve":
            assert j.state_now["body"] == kwargs["value"]["body"]
            assert j.state_now["checkpoints"] == [f"CP0{i}" for i in range(1, 9)]
            j.state["draft"] = kwargs["value"]
            return {"ok": True}
        return original(op, **kwargs)

    j.call = call
    replies = [x for _, x in answers(data)]

    def tx(_host, _path, _token, body):
        raw = replies.pop(0)
        return 200, {
            "model": body["model"],
            "choices": [
                {"finish_reason": "stop", "message": {"content": json.dumps(raw)}}
            ],
        }

    monkeypatch.setattr(memory, "lesson_ledger", lambda: None)
    monkeypatch.setattr(memory, "Budget", lambda ledger: gateway.Budget(tx))
    first = memory.approved(j)
    assert not replies and memory.approved(j) == first


def test_limit_depleted(data):
    j = Job()
    with pytest.raises(ValueError, match="capacity"):
        execute(j, [], 0)
    assert j.state_now["attempt"] == 0


@pytest.mark.parametrize(
    "message,reason",
    [
        ("Unsupported response_format", "format"),
        ("reasoning is required", "reasoning"),
        ("context_length_exceeded", "context"),
        ("max_tokens_exceeded", "output"),
        ("token_limit_exceeded", "token_budget"),
        ("invalid max_tokens", "limit"),
        ("content policy", "policy"),
        ("unknown", "bad_request"),
    ],
)
def test_error_transport(monkeypatch, message, reason):
    from unittest.mock import Mock

    conn = Mock()
    response = conn.getresponse.return_value
    response.status = 400
    response.read.return_value = json.dumps(
        {"error": {"metadata": {"raw": message + " PRIVATE"}}}
    ).encode()
    monkeypatch.setattr(gateway.http.client, "HTTPSConnection", lambda *a, **k: conn)
    status, detail, _ = gateway.post("openrouter.ai", "/", "stub", {})
    assert (status, detail) == (400, {"category": reason})
    response.read.assert_called_once_with(16384)
    response.read.return_value = b"<bad>"
    assert gateway.post("openrouter.ai", "/", "stub", {})[1] == {
        "category": "bad_request"
    }


@pytest.mark.parametrize(
    "param", ["response_format", "reasoning", "max_tokens", "max_tokens_exceeded"]
)
def test_adapt_without_losing_progress(data, monkeypatch, param, capsys):
    j = Job()
    ids = routing.Catalogue(["z/only:free"])
    ids.params = {k: {"max_tokens", "response_format", "reasoning"} for k in ids}
    monkeypatch.setattr(routing, "fetch_free", lambda: ids)
    requests = []
    error = (400, {"error": {"message": param + " PRIVATE"}})
    with pytest.raises(ValueError, match="capacity"):
        execute(j, [("writer", data[0]), ("", error), *answers(data)[1:2], ("", 503)], requests=requests)
    if len(requests) == 2:
        later(j)  # the only model rests for a minute first
        with pytest.raises(ValueError, match="capacity"):
            execute(j, [*answers(data)[1:2], ("", 503)], requests=requests)
    before, after = requests[1:3]
    if param == "max_tokens":
        assert (before["max_tokens"], after["max_tokens"]) == (800, 384)
    elif param == "max_tokens_exceeded":
        assert (before["max_tokens"], after["max_tokens"]) == (800, 1200)
    else:
        assert param in before and param not in after
    assert "PRIVATE" not in str(j.state) + capsys.readouterr().out
    assert j.state_now["body"] == data[0] and j.state_now["dialogue_ok"] == 0


def test_persist_profile_and_unknown_hold(data, monkeypatch):
    monkeypatch.setattr(routing, "fetch_free", lambda: ["z/only:free"])
    j = Job()
    refused = ("", (400, {"error": {"param": "response_format"}}))
    with pytest.raises(ValueError, match="capacity"):
        execute(j, [("writer", data[0]), refused, ("", 503)])
    later(j)
    requests = []
    with pytest.raises(ValueError, match="capacity"):
        execute(j, [("", 400)], requests=requests)
    assert "response_format" not in requests[0]
    assert j.state["performance"][-1]["code"] == "400_bad_request"
    later(j)
    with pytest.raises(ValueError, match="capacity"):
        execute(j, [])  # held for an hour
    assert j.state_now["body"] == data[0]
    assert not j.state_now["fails"].get("dialogs")


def test_no_rewrite_after_six_outages(data):
    j = Job()
    for i in range(6):
        seq = answers(data)[:1] if i == 0 else []
        with pytest.raises(ValueError, match="capacity"):
            execute(j, seq + [("", 503)] * 6)
        later(j)
    assert j.state_now["body"] == data[0]
    assert j.state_now["next"] == "dialog1"
    execute(j, answers(data)[1:])


def test_catalogue_preflight_and_embedded_error(data, monkeypatch):
    j = Job()
    ids = routing.Catalogue(["z/unsupported:free", "z/good:free"])
    ids.params = {ids[0]: {"response_format"}}
    monkeypatch.setattr(routing, "fetch_free", lambda: ids)
    requests = []
    embedded = (200, {"error": {"code": 400, "message": "context_length_exceeded"}})
    with pytest.raises(ValueError, match="capacity"):
        execute(j, [("writer", data[0]), ("", embedded)], requests=requests)
    assert {r["model"] for r in requests} == {"z/good:free"}
    assert j.state["performance"][-1]["code"] == "400_context"


def truncated(reason="length", used=0):
    return (
        "",
        (
            200,
            {
                "model": "mock",
                "usage": {"completion_tokens": used},
                "choices": [{"finish_reason": reason, "message": {"content": "PASS"}}],
            },
        ),
    )


def test_adaptive_restart_and_approval(data, monkeypatch):
    monkeypatch.setattr(routing, "fetch_free", lambda: ["z/only:free"])
    j = Job()
    requests = []
    limits = []
    for used in (0, 1200, 1600):
        with pytest.raises(ValueError, match="capacity"):
            seq = ([("writer", data[0])] if not requests else []) + [truncated(None if used else "length", used)]
            execute(j, seq, requests=requests)
        limits.append(j.state["performance"][-1]["next_limit"])
        later(j)
    assert limits == [1200, 1600, 1600]
    assert [r["max_tokens"] for r in requests] == [800, 800, 1200]  # the third was refused, the ceiling rests an hour
    assert j.state_now["body"] == data[0]
    assert not j.state_now["fails"].get("dialogs")


def test_no_growth_on_policy_or_unknown(data):
    j = Job()
    for reason in ("content_filter", None):
        with pytest.raises(ValueError, match="capacity"):
            execute(j, [truncated(reason, 799)])
        assert "level" not in j.state_now["profiles"]["words"]


def test_adaptive_ceiling_and_request_budget(data, monkeypatch):
    profile = {}
    for _ in range(6):
        routing.grow(profile, "dialogs")
    assert routing.output_limit("dialogs", profile, "x") == 2500
    assert routing.output_limit("dialogs", profile, "é" * 900) == 1944
    with pytest.raises(gateway.Denied):
        routing.output_limit("dialogs", profile, "x" * 3744)
    api = gateway.Budget(lambda *_: pytest.fail("unexpected network"))
    with pytest.raises(gateway.Denied, match="route"):
        api.generate(routing.OR, "x", 1025)
    api.lesson_mode = True
    with pytest.raises(gateway.Denied, match="route"):
        api.generate(routing.OR, "x", 2501)
    with pytest.raises(gateway.Denied, match="run_budget"):
        api.generate(routing.OR, "x" * 1245, 2500)
    assert not api.calls


def test_an_author_never_approves_its_own_lesson(data):
    """The asked model may be another one than the model that answers."""
    j = Job()
    own = (200, {"model": "test/f:free", "choices": [{"finish_reason": "stop", "message": {"content": json.dumps(PASS)}}]})

    def tx(host, path, token, body):
        if len(sent) == 4:
            sent.append(body["model"])
            return own
        if len(sent) > 4:
            return 503, {}
        sent.append(body["model"])
        text = json.dumps(answers(data)[len(sent) - 1][1])
        return 200, {"model": "test/f:free", "choices": [{"finish_reason": "stop", "message": {"content": text}}], "usage": {}}

    sent = []
    api = gateway.Budget(tx)
    api.job, api.version, api.history, api.verified, api.correction = j, "test", {}, [], None
    api.course_plan = ce.prepare([], {})[0] | {"policy": 152}
    api.resources = {"openrouter": {"ready": True, "used": 0, "cap": 12}}
    with pytest.raises(ValueError, match="capacity"):
        a.generate(j.n, api, ())
    assert len(sent) == 5 and "verdict" not in j.state_now
    assert j.state["performance"][-1]["code"] != "pass"


@pytest.mark.parametrize("error, reason", [(FileNotFoundError("x"), "assets"), (ValueError("shorten review"), "review_input")])
def test_a_lesson_that_cannot_be_put_together_waits(data, monkeypatch, error, reason):
    j = Job()
    with pytest.raises(ValueError, match="capacity"):
        execute(j, answers(data)[:4] + [("", 503)])
    later(j)

    def broken(*_):
        raise error

    monkeypatch.setattr(s, "compose", broken)
    with pytest.raises(ValueError, match="capacity"):
        execute(j, [])
    assert j.state_now["wait_reason"] == reason and j.state_now["body"]["dialogs"] == data[1]["dialogs"]


def test_one_wrong_talk_of_two_leaves_the_other(data):
    rows = deepcopy(data[1]["dialogs"])
    rows[5] = ["bad", ""]
    state = {"body": deepcopy(data[0]), "pending": {}, "fix": {}}
    api = SimpleNamespace(course_plan=ce.prepare([], {})[0] | {"policy": 152}, history={}, verified=[], correction=None)
    assert not s.apply_section({"dialogs": rows}, "dialogs", state, api, ())
    assert state["dialogue_ok"] == 0 and state["pending"]["dialogs"]["dialogs"][:4] == rows[:4]

