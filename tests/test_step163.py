"""Existing synthetic fixtures only. No live generation."""

# ruff: noqa: F811
import json
from copy import deepcopy
from types import SimpleNamespace

import pytest
from test_staged import FAIL, PASS, data  # noqa: F401
from test_step16 import answers
from test_step161 import job

from acl_factory import (
    agents,
    course_engine,
    free_routes,
    gateway,
    lesson_budget,
    staged,
    section_repair,
)
from acl_factory import model_routing as routing


def run(j, seq, monkeypatch, requests):
    def tx(host, path, token, body):
        requests.append(body)
        key = body["model"]
        assert key.endswith(":free")
        raw = seq.pop(0)
        if isinstance(raw, int):
            return raw, {}
        return 200, {
            "model": key,
            "choices": [
                {"finish_reason": "stop", "message": {"content": json.dumps(raw)}}
            ],
            "usage": {"total_tokens": 90},
        }

    api = gateway.Budget(tx)
    api.job = j
    api.version = "v"
    api.history = {}
    api.verified = []
    api.correction = None
    api.course_plan = course_engine.prepare([], {})[0] | {"policy": 152}
    api.resources = {"openrouter": {"ready": True, "used": 0, "cap": len(seq)}}
    api.free_ids = [
        "test/a:free",
        "test/b:free",
        "test/c:free",
        "test/d:free",
        "test/e:free",
    ]

    def prepare(api, pool, routes):
        api.smart = True
        api.probes = {}
        return pool

    monkeypatch.setattr(free_routes, "prepare", prepare)
    return agents.generate(2, api, ())


def test_checkpoint_and_patch(data, monkeypatch):
    j = job()
    seq = [x[1] for x in answers(data)]
    bad = deepcopy(seq[3])
    bad.update(grammar="X", extra="SECRET")
    bad["examples"][1] = data[1]["dialogs"][0]
    requests = []
    with pytest.raises(ValueError, match="capacity"):
        run(j, [*seq[:3], bad, 503], monkeypatch, requests)
    assert j.state_now["units"]["examples"] == [True, False]
    assert j.state_now["units"]["homework"]
    assert "SECRET" not in repr(j.state_now)
    prior = j.state_now["contributors"]["grammar"][0]
    patch = {"examples": [data[2]["examples"][1]], "grammar": data[2]["grammar"]}
    run(j, [patch, PASS], monkeypatch, requests)
    assert requests[-2]["max_tokens"] == 300
    assert j.state["performance"][-2]["grammar_shape"] == "exact"
    assert j.state_now["verdict"] == "PASS"
    assert prior in j.state_now["owners"]["grammar"]
    assert j.state_now["reviewer"] not in j.state_now["owners"]["grammar"]
    assert j.state_now["body"]["examples"] == data[2]["examples"]


def test_word_slot(data):
    s = {"slots": {}, "body": {}, "fix": {}, "pending": {}}
    api = SimpleNamespace(
        measurements={},
        history={},
        verified=[],
        course_plan=course_engine.prepare([], {})[0],
    )

    def accept(o):
        return section_repair.accept(
            o, "words", s, api, (), "author", staged.apply_section, staged.normalize
        )

    d = deepcopy(data[0])
    d["words"][1] = None
    assert not accept(d)
    assert section_repair.request(s, "words", api)[0] == {"words": [["ZH", "EN"]]}
    assert api.edit_limit == 100
    assert accept({"words": [data[0]["words"][1]]})
    assert s["body"] == data[0]


def test_review_targets_only_one_example(data, monkeypatch):
    j = job()
    fail = deepcopy(FAIL)
    fail["issues"][0].update(section="examples", index=0, required_action="SECRET")
    req = []
    with pytest.raises(ValueError, match="capacity"):
        run(j, [x[1] for x in answers(data)[:4]] + [fail], monkeypatch, req)
    assert j.state_now["units"]["examples"] == [False, True]
    run(j, [{"examples": data[2]["examples"][:1]}, PASS], monkeypatch, req)
    assert j.state_now["verdict"] == "PASS" and "SECRET" not in repr(req)
    assert req[-2]["max_tokens"] == 150
    assert j.state["performance"][-2]["grammar_shape"] == "exact"


@pytest.mark.parametrize("bad", ["2.5", "-1", "2026", "5th", "ID5", "5/6"])
def test_non_counts(bad):
    assert section_repair.clean(bad, "homework") == bad


def test_normalization():
    assert section_repair.clean(" 5  words！", "homework") == "five words!"
    with pytest.raises(ValueError):
        section_repair.project({"other": []}, ["words"], {})


def test_quarantine(monkeypatch):
    monkeypatch.setattr(free_routes.time, "time", lambda: 10000)
    e = {
        "provider": "groq",
        "role": "grammar",
        "code": "schema",
        "model": "demo",
        "epoch": 9990,
        "sent": True,
    }

    def rank(events):
        return free_routes.weight(events, "grammar", "demo", "groq")

    assert rank([e, e]) < rank([e])
    assert rank([e] * 3) is None
    assert rank([e] * 2 + [dict(e, new_units=1)]) is not None
    assert rank([dict(e, epoch=9000)] * 3) is not None
    assert rank([dict(e, code="quota")] * 3) is not None


def test_independent_later():
    api = SimpleNamespace(
        defer_review=True,
        resources={"groq": {"ready": True, "cap": 4}},
        calls={},
        blocked=set(),
        unavailable=set(),
    )
    assert routing.choose(api, [free_routes.GROQ], "grammar", set(), [], set())
    assert not routing.choose(
        api, [free_routes.GROQ], "review", {"gptoss20b"}, [], set()
    )


def test_groq_structured_and_headers(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "stub")
    ledger = lesson_budget.RemoteLedger()
    ledger.request = lambda **kw: (
        "ok" if "wait" in kw else "00000000-0000-0000-0000-000000000001"
    )

    def tx(host, path, key, body):
        assert body["response_format"]["json_schema"]["schema"]["required"] == [
            "examples"
        ]
        return (
            200,
            {
                "model": free_routes.GROQ,
                "choices": [{"finish_reason": "stop", "message": {"content": "{}"}}],
            },
            {
                "X-Ratelimit-Limit-Requests": "100",
                "x-ratelimit-remaining-tokens": "14",
                "secret": "never",
            },
        )

    api = gateway.Budget(tx, ledger=ledger)
    api.smart = api.lesson_mode = api.v161 = True
    api.profile = {}
    api.rate_state = {}
    api.shape = {"examples": [["ZH", "EN"]]}
    api.generate(free_routes.GROQ, "x", 150)
    assert "groq" in api.blocked and api.measurements["groq_limit_requests"] == 100
    assert "never" not in repr(api.measurements)


def test_local_qa_survives_review_outage(data, monkeypatch):
    j = job()
    with pytest.raises(ValueError, match="capacity"):
        run(j, [x[1] for x in answers(data)[:4]] + [503], monkeypatch, [])
    assert "CP07" in j.state_now["checkpoints"]
    assert "CP08" not in j.state_now["checkpoints"]
    assert not j.state_now.get("verdict")
