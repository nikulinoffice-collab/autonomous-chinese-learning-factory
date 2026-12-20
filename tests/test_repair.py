"""Nonlinguistic fixtures. No API, media, archive or channel access."""

import json

import pytest

from acl_factory import agents, course_engine, gateway, memory, repair


class Job:
    def __init__(self):
        self.cache = {}
        self.stages = []

    def load(self, k):
        return self.cache.get(k)

    def save(self, k, v):
        self.cache[k] = v

    def mark(self, x):
        self.stages.append(x)


@pytest.fixture
def case(monkeypatch, markers):
    monkeypatch.setattr(
        agents,
        "normalize_hanzi",
        lambda z, lo, hi: z if isinstance(z, str) and lo <= len(z) <= hi else fail(),
    )
    monkeypatch.setattr(agents, "reading", lambda z: " ".join("x" for _ in z))
    p, _ = course_engine.prepare([], {})
    d = memory.payload(markers)
    d.update(scene="Marker Alpha", homework="X X X", grammar="X X X X")
    for i, r in enumerate(d["dialogs"] + d["examples"]):
        r[0] = chr(65 + i % 8) + chr(97 + i)
    return p, d


def fail():
    raise ValueError("length")


def test_batch(case):
    p, d = case
    assert not repair.scan(d, p, (), {})
    d["dialogs"][1] = ["*" * 11, "X"]
    d["examples"][1] = d["words"][1]
    d["words"][4] = []
    d["grammar"] = ""
    errors = repair.scan(d, p, (), {"A": 1})
    assert set(errors) == {
        "dialogs[1]",
        "examples[1]",
        "words[4]",
        "grammar",
        "words[0]",
    }
    with pytest.raises(ValueError):
        repair.patch(d, errors, {"grammar": "X"})
    with pytest.raises(ValueError):
        repair.patch(d, errors, {**errors, "scene": "X"})
    with pytest.raises(ValueError):
        repair.decode('{"a":1,"a":2}')


def test_envelope(case):
    p, d = case
    d["dialogs"][0][0] = "A" * 10
    assert not repair.scan(d, p, (), {})
    for i, x in enumerate(d["dialogs"][:4]):
        x[0] = chr(65 + i) * 10
    assert len(repair.scan(d, p, (), {})) == 4
    assert repair.bounds("words", p) == (1, 4)
    assert repair.bounds("examples", {"limit": 16}) == (2, 16)


def simulate(monkeypatch, job, case, answers, left, version="v"):
    monkeypatch.setenv("OPENROUTER_API_KEY", "test")
    for k in ("GROQ_API_KEY", "ZAI_API_KEY", "CLOUDFLARE_API_TOKEN"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setattr("acl_factory.art.register", lambda u: None)
    monkeypatch.setattr("acl_factory.art.wrap", lambda s: None)
    p, _d = case

    def tx(host, path, token, body):
        model, text = answers.pop(0)
        return 200, {
            "model": model,
            "choices": [{"finish_reason": "stop", "message": {"content": text}}],
        }

    api = gateway.Budget(tx)
    api.job = job
    api.version = version
    api.course_plan = p
    api.history = {}
    api.verified = []
    api.correction = None
    api.resources = {"openrouter": {"ready": True, "used": 12 - left, "cap": 12}}
    return agents.generate(1, api)


def test_recover_review_and_patch(monkeypatch, case):
    _p, d = case
    job = Job()
    delta = {"dialogs[0]": d["dialogs"][0], "examples[1]": d["examples"][1]}
    d["dialogs"][0] = ["_" * 12, "X"]
    d["examples"][1] = d["words"][0]
    with pytest.raises(ValueError, match="capacity"):
        simulate(monkeypatch, job, case, [("first", json.dumps(d))], 2)
    assert "script/fields_2" in job.stages
    result = simulate(
        monkeypatch,
        job,
        case,
        [("second", json.dumps(delta)), ("first", "PASS"), ("critic", "PASS")],
        4,
    )
    assert result[2][-1].startswith("reviewed by ")
    assert result[0].words[1].hanzi == "B"
    assert result[0].sentences[0].hanzi == delta["dialogs[0]"][0]


def test_resume_with_one_slot(monkeypatch, case):
    p, d = case
    job = Job()
    with pytest.raises(ValueError, match="capacity"):
        simulate(monkeypatch, job, case, [], 1)
    assert not job.cache
    with pytest.raises(ValueError, match="capacity"):
        simulate(
            monkeypatch, job, case, [("first", json.dumps(d)), ("first", "PASS")], 2
        )
    with pytest.raises(ValueError, match="capacity"):
        simulate(monkeypatch, job, case, [], 1, "stale")
    assert simulate(monkeypatch, job, case, [("critic", "PASS")], 1)[0].plan == p


def test_failed_review_persists(monkeypatch, case):
    _p, d = case
    job = Job()
    with pytest.raises(ValueError, match="capacity"):
        simulate(
            monkeypatch,
            job,
            case,
            [("writer", json.dumps(d)), ("critic", "FAIL grammar: X")],
            2,
        )
    assert json.loads(job.cache[repair.KEY])["feedback"].startswith("FAIL")
    with pytest.raises(ValueError, match="capacity"):
        simulate(monkeypatch, job, case, [], 1)
