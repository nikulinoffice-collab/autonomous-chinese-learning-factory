"""Offline markers, never actual lesson content."""

import json
from copy import deepcopy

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
        self.state = {"work152": [], "performance": []}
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
    monkeypatch.setattr(routing, "fetch_free", list)
    monkeypatch.setenv("OPENROUTER_API_KEY", "stub")
    for k in ("GROQ_API_KEY", "ZAI_API_KEY", "CLOUDFLARE_API_TOKEN"):
        monkeypatch.delenv(k, raising=False)
    d = memory.payload(markers)
    d.update(scene="Alpha Marker", grammar="X X X X", homework="X X X")
    for i, r in enumerate(d["dialogs"] + d["examples"]):
        r[0] = chr(65 + i % 8) + chr(97 + i)
    return [{k: d[k] for k in keys} for keys in s.FIELDS.values()]


def execute(job, answers, left=12, requests=None):
    def tx(host, path, token, body):
        assert host == "openrouter.ai" and body["provider"]["max_price"] == {
            "prompt": 0,
            "completion": 0,
        }
        assert body["model"] == "openrouter/free" or body["model"].endswith(":free")
        if requests is not None:
            requests.append(body)
        model, raw = answers.pop(0)
        if isinstance(raw, tuple):
            return raw
        if type(raw) == int:
            return raw, {}
        text = raw if isinstance(raw, str) else json.dumps(raw)
        return 200, {
            "model": model,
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


def test_complete_and_resume(data):
    j = Job()
    result = execute(j, [("writer", d) for d in data] + [("critic", PASS)])
    assert result[2][-1] == "reviewed by openrouter/free"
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
    j = Job()
    execute(
        j,
        [
            ("writer", data[0]),
            ("writer", {"dialogs": old["dialogs"]}),
            ("writer", data[2]),
            ("critic", PASS),
        ],
    )


def test_independent_repair(data):
    j = Job()
    with pytest.raises(ValueError, match="capacity"):
        execute(j, [("author", d) for d in data] + [("reviewer", FAIL)])
    assert j.state_now["next"] == "grammar"
    answers = [
        ("author", data[2]),
        ("replacement", data[2]),
        ("author", PASS),
        ("independent", PASS),
    ]
    execute(j, answers)
    assert not answers and j.state_now["reviewer"] == "independent"


def test_bad_json_and_partial(data):
    j = Job()
    bad = deepcopy(data[1])
    bad["dialogs"][5] = []
    with pytest.raises(ValueError, match="capacity"):
        execute(j, [("bad", "{"), ("author", data[0]), ("other", bad)])
    assert j.state_now["dialogue_ok"] == 0
    corrected = deepcopy(data[1])
    corrected["dialogs"][0] = None
    execute(
        j,
        [
            ("fixed", corrected),
            ("author", data[2]),
            ("other", PASS),
            ("independent", PASS),
        ],
    )
    assert j.state_now["body"]["dialogs"] == data[1]["dialogs"]


def test_corrupt_latest(data):
    j = Job()
    with pytest.raises(ValueError):
        execute(j, [("author", data[0])], 2)
    j.state_now["body"]["scene"] = "corrupt"
    execute(j, [("author", d) for d in data[1:]] + [("critic", PASS)])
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
    execute(j, [("writer", d) for d in data] + [("critic", PASS)])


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
    assert routing.score([{"role": "words", "ok": 0, "model": "a"}], "words", "a") < 50


def test_rotation_and_reserve(data, monkeypatch):
    j = Job()
    with pytest.raises(ValueError, match="capacity"):
        execute(j, [], 1)
    monkeypatch.setattr(routing, "fetch_free", lambda: ["a/one:free", "a/two:free"])
    execute(j, [("a/two:free", d) for d in data] + [("a/one:free", PASS)])
    assert j.state_now["reviewer"] == "one"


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
                        execute(j, [("writer", data[0])], 2)
                    calls += 1
                start = 1 if j.state["work152"] else 0
                execute(j, [("writer", d) for d in data[start:]] + [("critic", PASS)])
                assert j.state_now["verdict"] == "PASS"
                calls += 4 - start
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


def test_dependency_rebuild(data):
    j = Job()
    problem = deepcopy(FAIL)
    problem["issues"][0]["section"] = "words"
    with pytest.raises(ValueError, match="capacity"):
        execute(j, [("writer", part) for part in data] + [("critic", problem)])
    with pytest.raises(ValueError, match="capacity"):
        execute(j, [("new", data[0])], 2)
    assert j.state_now["next"] == "dialogs"
    assert set(j.state_now["body"]) == {"words", "scene"}
    assert j.state_now["owners"]["words"] == ["new", "writer"]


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
    replies = [*data, PASS]

    def tx(*args):
        raw = replies.pop(0)
        return 200, {
            "model": "author" if replies else "critic",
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
    ids = routing.Catalogue(["z/one:free", "z/two:free", "z/three:free"])
    ids.params = {k: {"max_tokens", "response_format", "reasoning"} for k in ids}
    monkeypatch.setattr(routing, "fetch_free", lambda: ids)
    requests = []
    error = (400, {"error": {"message": param + " PRIVATE"}})
    with pytest.raises(ValueError, match="capacity"):
        execute(
            j,
            [("writer", data[0]), ("", error), ("z/three:free", data[1])],
            requests=requests,
        )
    assert requests[1]["model"] != requests[2]["model"]
    assert "reasoning" not in requests[0]
    if param.startswith("max_tokens"):
        assert requests[2]["max_tokens"] == (384 if param == "max_tokens" else 2000)
    else:
        assert param in requests[1] and param not in requests[2]
    assert "PRIVATE" not in str(j.state) + capsys.readouterr().out
    assert j.state_now["body"] == data[0] | data[1]
    execute(j, [("z/two:free", data[2]), ("z/one:free", PASS)])
    assert j.state_now["stage"] == "CP08"


def test_persist_profile_and_unknown_hold(data):
    j = Job()
    with pytest.raises(ValueError, match="capacity"):
        execute(
            j,
            [("writer", data[0]), ("", (400, {"error": {"param": "response_format"}}))],
        )
    requests = []
    with pytest.raises(ValueError, match="capacity"):
        execute(j, [("", 400)], requests=requests)
    assert "response_format" not in requests[0]
    with pytest.raises(ValueError, match="capacity"):
        execute(j, [])
    assert j.state_now["body"] == data[0]
    assert not j.state_now["fails"].get("dialogs")
    assert j.state["performance"][-1]["code"] == "400_bad_request"


def test_migrate_only_verified_draft(data, monkeypatch):
    j = Job()
    with pytest.raises(ValueError, match="capacity"):
        execute(j, [("writer", data[0]), ("", 400)])
    old = j.state_now
    old.update(version="prior", fails={"dialogs": 2}, avoid={"dialogs": ["old"]})
    record = j.state["work152"][0]
    record["hash"] = s.digest(old)
    monkeypatch.setattr(s, "LEGACY_CP02", record["hash"])
    j.state["work152"] = [record]
    with pytest.raises(ValueError, match="capacity"):
        execute(j, [], 0)
    assert j.state_now["version"] == "test" and not j.state_now["fails"]
    assert j.state_now["body"] == data[0]
    assert j.state_now["next"] == "dialogs"
    old["body"] = {}
    j.state["work152"] = [record]
    with pytest.raises(ValueError, match="capacity"):
        execute(j, [], 0)
    assert j.state_now["body"] == {}


def test_no_rewrite_after_six_outages(data):
    j = Job()
    for i in range(6):
        answers = [("writer", data[0])] if i == 0 else []
        with pytest.raises(ValueError, match="capacity"):
            execute(j, answers + [("", 503)])
    assert j.state_now["body"] == data[0]
    assert j.state_now["next"] == "dialogs"
    execute(j, [("writer", data[1]), ("writer", data[2]), ("critic", PASS)])


def test_catalogue_preflight_and_embedded_error(data, monkeypatch):
    j = Job()
    ids = routing.Catalogue(["z/unsupported:free"])
    ids.params = {ids[0]: {"response_format"}}
    monkeypatch.setattr(routing, "fetch_free", lambda: ids)
    requests = []
    with pytest.raises(ValueError, match="capacity"):
        execute(
            j,
            [
                ("writer", data[0]),
                (
                    "",
                    (
                        200,
                        {"error": {"code": 400, "message": "context_length_exceeded"}},
                    ),
                ),
            ],
            requests=requests,
        )
    assert requests[-1]["model"] == "openrouter/free"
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


def test_adaptive_restart_and_approval(data):
    j = Job()
    requests = []
    with pytest.raises(ValueError, match="capacity"):
        execute(j, [("writer", data[0]), truncated()], requests=requests)
    assert j.state_now["profiles"]["dialogs"]["level"] == 1
    assert j.state["performance"][-1]["next_limit"] == 2000
    with pytest.raises(ValueError, match="capacity"):
        execute(j, [truncated(None, 2000)], requests=requests)
    assert j.state_now["body"] == data[0]
    assert not j.state_now["fails"].get("dialogs")
    with pytest.raises(ValueError, match="capacity"):
        execute(
            j,
            [("writer", data[1]), ("writer", data[2]), truncated()],
            requests=requests,
        )
    assert "verdict" not in j.state_now
    assert j.state_now["next"] == "review"
    execute(j, [("critic", PASS)], requests=requests)
    assert [r["max_tokens"] for r in requests] == [
        800,
        1500,
        2000,
        2500,
        1000,
        800,
        1200,
    ]
    assert j.state_now["stage"] == "CP08"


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


def test_previous_version_preserves_compatibility(data, monkeypatch):
    j = Job()
    with pytest.raises(ValueError, match="capacity"):
        execute(
            j,
            [("writer", data[0]), ("", (400, {"error": {"param": "response_format"}}))],
        )
    old = j.state_now
    old["version"] = s.PREVIOUS_VERSION
    j.state["work152"][0]["hash"] = s.digest(old)
    j.state["work152"] = j.state["work152"][:1]
    requests = []
    execute(
        j,
        [("writer", data[1]), ("writer", data[2]), ("critic", PASS)],
        requests=requests,
    )
    assert requests[0]["max_tokens"] == 1500 and "response_format" not in requests[0]
    assert j.state_now["version"] == "test"
