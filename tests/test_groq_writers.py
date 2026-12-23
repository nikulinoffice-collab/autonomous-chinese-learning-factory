"""Large Groq models may write, and one of them always stays free to review. No inference."""

import json
from types import SimpleNamespace

import pytest
from test_starter import BLIND, FINE, OK, ONE, tool  # noqa: F401

from acl_factory import agents, art, course_engine, gateway, lesson_budget, memory
from acl_factory import free_routes as f
from acl_factory import model_routing as routing

pytestmark = pytest.mark.usefixtures("anygoal")

QWEN, LARGE = f.REVIEWERS
WRITING = ("words", "dialog1", "dialog2", "grammar")


def api_for(*listed, **more):
    probes = {"groq": {"status": 200, "listed": True, "reviewers": list(listed)}}
    base = {"smart": True, "resources": {"groq": {"ready": True, "used": 0, "cap": 60}}, "blocked": set(), "calls": {},
            "unavailable": set(), "rate_state": {}, "profile": {}, "probes": probes}
    return SimpleNamespace(**base | more)


def budget(tx, monkeypatch, *listed):
    monkeypatch.setenv("GROQ_API_KEY", "stub")
    ledger = lesson_budget.RemoteLedger()
    ledger.request = lambda **kw: "ok" if "wait" in kw else "00000000-0000-0000-0000-000000000001"
    api = gateway.Budget(tx, ledger=ledger)
    for k, v in vars(api_for(*listed)).items():
        if k not in ("calls", "blocked"):
            setattr(api, k, v)
    api.lesson_mode = api.v161 = True
    return api


@pytest.mark.parametrize("role", WRITING)
def test_the_larger_model_writes_and_qwen_reviews(role):
    api = api_for(QWEN, LARGE)
    assert routing.choose(api, [f.GROQ], role, set(), [], set()) == (f.GROQ, LARGE)
    assert routing.choose(api, [f.GROQ], "review", {"gptoss120b"}, [], set()) == (f.GROQ, QWEN)
    # The other large model never becomes an author of the same lesson.
    # Talks wait for the larger model: of nineteen drafts the other two wrote one.
    api.unavailable = {LARGE}
    small = (f.GROQ, f.GROQ) if role == "grammar" else None
    assert routing.choose(api, [f.GROQ], role, {"gptoss120b"}, [], set()) == small
    assert routing.choose(api, [f.GROQ], role, set(), [], set()) == (small and (f.GROQ, QWEN))


def test_unfinished_lines_count_as_authorship():
    api = api_for(QWEN, LARGE, drafting={"gptoss120b"})
    assert routing.choose(api, [f.GROQ], "dialog1", set(), [], set()) == (f.GROQ, LARGE)
    api.unavailable = {LARGE}
    assert routing.choose(api, [f.GROQ], "grammar", set(), [], set()) == (f.GROQ, f.GROQ)


@pytest.mark.parametrize("only", [QWEN, LARGE])
def test_a_single_large_model_only_reviews(only):
    api = api_for(only)
    assert routing.choose(api, [f.GROQ], "words", set(), [], set()) == (f.GROQ, f.GROQ)
    assert routing.choose(api, [f.GROQ], "review", {"gptoss20b"}, [], set()) == (f.GROQ, only)


def test_same_model_from_another_provider_keeps_the_reviewer():
    row = {"id": "openai/gpt-oss-120b:free", "pricing": {"prompt": 0, "completion": 0},
           "architecture": {"output_modalities": ["text"]}, "supported_parameters": ["max_tokens", "response_format"]}
    api = api_for(QWEN, LARGE, free_ids=routing.catalogue([row]))
    api.resources = {"openrouter": {"ready": True, "used": 0, "cap": 45}, "groq": {"ready": True, "used": 0, "cap": 60}}
    assert routing.choose(api, [routing.OR], "words", set(), [], set()) == (routing.OR, row["id"])
    assert routing.choose(api, [routing.OR, f.GROQ], "words", {"qwen3827b"}, [], set())[1] == QWEN
    assert routing.choose(api, [routing.OR], "words", {"qwen3827b"}, [], set()) is None


def test_results_outweigh_the_first_try():
    bad = lambda role: [{"sent": True, "model": "gptoss120b", "role": role, "provider": "groq", "code": "fields", "issues": [i],  # noqa: E731
                         "http_status": 200, "tokens": 600, "epoch": 1} for i in range(6)]
    assert routing.choose(api_for(QWEN, LARGE), [f.GROQ], "grammar", set(), bad("grammar"), set()) == (f.GROQ, QWEN)
    # One refused draft gave the pen to Qwen, and none of its nine measured drafts was a talk.
    for role in ("words", "dialog1", "dialog2"):
        assert routing.choose(api_for(QWEN, LARGE), [f.GROQ], role, set(), bad(role), set()) == (f.GROQ, LARGE)
    # A model of another provider may take over after bad results.
    api = api_for(QWEN, LARGE, free_ids=routing.catalogue([{"id": "vendor/other-model:free", "pricing": {"prompt": 0, "completion": 0},
                  "architecture": {"output_modalities": ["text"]}, "supported_parameters": ["max_tokens", "response_format"]}]))
    api.resources["openrouter"] = {"ready": True, "used": 0, "cap": 45}
    assert routing.choose(api, [routing.OR, f.GROQ], "words", set(), bad("words"), set())[0] == routing.OR


@pytest.mark.parametrize("model,effort,schema", [(QWEN, "none", False), (LARGE, "low", True), (f.GROQ, "low", True)])
def test_writer_request(monkeypatch, model, effort, schema):
    seen = []

    def tx(host, path, key, body):
        seen.append(body)
        return 200, {"model": model, "choices": [{"finish_reason": "stop", "message": {"content": "{}"}}]}

    api = budget(tx, monkeypatch, QWEN, LARGE)
    api.shape = {"examples": [["ZH", "EN"]]}
    api.edit_limit = 150
    assert routing.invoke(api, f.GROQ, model, "JSON", "grammar")[1] == agents.identity(model)
    body = seen[0]
    assert (body["model"], body["reasoning_effort"]) == (model, effort)
    assert body["response_format"]["type"] == ("json_schema" if schema else "json_object")
    # Thinking and the answer share one limit, so a short repair needs room for both.
    assert body["max_tokens"] == (400 if schema else 150)
    # After a refused schema the plain JSON mode stays, nineteen measured drafts came in it.
    api.profile["skip_schema"] = True
    routing.invoke(api, f.GROQ, model, "JSON", "grammar")
    assert seen[1].get("response_format") == {"type": "json_object"}


def test_unlisted_model_is_never_called(monkeypatch):
    api = budget(lambda *_: pytest.fail("no request expected"), monkeypatch, QWEN)
    for model in (LARGE, "paid/model"):
        with pytest.raises(gateway.Denied, match="not_free"):
            routing.invoke(api, f.GROQ, model, "JSON", "words")


def lesson(tool, monkeypatch, refuse=()):  # noqa: F811
    """A whole first lesson with the real code while only Groq answers."""
    monkeypatch.delenv("OPENROUTER_API_KEY")
    probe = {"status": 200, "listed": True, "reviewers": [QWEN, LARGE]}
    monkeypatch.setattr(f, "probe", lambda name: dict(probe))
    monkeypatch.setattr(art, "register", lambda unit: None)  # stroke drawings exist only in the production image
    job, sent = tool.Job(), []

    def tx(host, path, key, body):
        assert host == "api.groq.com"
        text, model = body["messages"][0]["content"], body["model"]
        if model in refuse:
            sent.append((model, "refused"))
            return 400, {"error": {"message": "stub"}}
        if "Talks:" in text:
            kind, out = "review", FINE
        elif "strict Mandarin teacher" in text:
            kind, out = "review", BLIND(text)
        elif "Independent Mandarin audit" in text:
            kind, out = "review", OK
        elif "One coherent" in text:
            kind, out = "write", ONE[2 if "Later the same day" in text else 1]
        elif "two short talks" in text:
            kind, out = "write", {**ONE[0], "dialogs": ONE[1]["dialogs"] + ONE[2]["dialogs"]}
        else:
            shape = json.JSONDecoder().raw_decode(text.split("Replace placeholders: ")[1])[0]
            kind, out = "write", {k: v for k, v in {**ONE[0], **ONE[3]}.items() if k in shape}
        sent.append((model, kind))
        return 200, {"model": model, "usage": {"total_tokens": 500},
                     "choices": [{"finish_reason": "stop", "message": {"content": json.dumps(out, ensure_ascii=False)}}]}

    for _ in range(12):
        api = budget(tx, monkeypatch, QWEN, LARGE)
        api.job, api.version, api.history, api.verified, api.correction = job, "test", memory.index([]), [], None
        api.course_plan = course_engine.prepare([], {})[0] | {"policy": 152}
        api.resources = {"groq": {"ready": True, "enabled": True, "used": len(sent), "cap": 60}}
        try:
            agents.generate(1, api, ())
            break
        except (ValueError, gateway.Denied):
            data = job.state["work152"][0]["data"]
            data.pop("retry_at", None)
            job.state["work152"][0]["hash"] = tool.staged.digest(data)
    return job.state["work152"][0]["data"], sent


def test_groq_alone_finishes_a_lesson(tool, monkeypatch):  # noqa: F811
    data, sent = lesson(tool, monkeypatch)
    assert data["verdict"] == "PASS" and len(sent) == 5
    assert {m for m, kind in sent if kind == "write"} == {LARGE}
    assert {m for m, kind in sent if kind == "review"} == {QWEN}
    assert data["reviewer"] == "qwen3827b" and data["body"]["scene"] == "How to Greet People"


def test_another_model_takes_over_after_a_refusal(tool, monkeypatch):  # noqa: F811
    data, sent = lesson(tool, monkeypatch, {QWEN})
    assert data["verdict"] == "PASS"
    writers = {m for m, kind in sent if kind == "write"}
    reviewers = {m for m, kind in sent if kind == "review"}
    assert QWEN not in writers | reviewers and not writers & reviewers
    # A refused model rests for an hour instead of being asked in every run.
    assert sent.count((QWEN, "refused")) <= 4


def test_a_busy_model_does_not_close_the_others(monkeypatch):
    """One model used up its day. Groq is asked again in a minute, but with another model."""
    api = budget(lambda *_: (429, {}, {"Retry-After": "18000"}), monkeypatch, QWEN, LARGE)
    waits = []
    api.ledger.request = lambda **kw: waits.append(kw["wait"]) or "ok" if "wait" in kw else "00000000-0000-0000-0000-000000000001"
    api.groq_model = QWEN
    with pytest.raises(gateway.Denied, match="quota"):
        api.generate(f.GROQ, "x", 400)
    assert api.scope == "model" and api.wait_seconds == 18000 and waits == [60]
    assert api.rate_state == {QWEN: 1}
    # The next run skips only this model.
    later = api_for(QWEN, LARGE, quarantined={QWEN})
    assert routing.choose(later, [f.GROQ], "review", {"gptoss20b"}, [], set()) == (f.GROQ, LARGE)


def test_a_model_that_answers_again_forgets_its_refusals(monkeypatch):
    answer = {"model": QWEN, "choices": [{"finish_reason": "stop", "message": {"content": "{}"}}]}
    api = budget(lambda *_: (200, answer, {}), monkeypatch, QWEN, LARGE)
    api.groq_model, api.rate_state = QWEN, {QWEN: 3, LARGE: 2}
    api.generate(f.GROQ, "x", 400)
    assert api.rate_state == {LARGE: 2}


def test_a_model_that_must_think_is_never_told_not_to(monkeypatch):
    """Four of eleven free models answered such a request with an error. The model list says which."""
    monkeypatch.setenv("OPENROUTER_API_KEY", "stub")
    row = {"pricing": {"prompt": 0, "completion": 0}, "architecture": {"output_modalities": ["text"]},
           "supported_parameters": ["max_tokens", "response_format", "reasoning"]}
    free = routing.catalogue([
        row | {"id": "z/brief:free", "reasoning": {"mandatory": True, "supported_efforts": ["high", "low"]}},
        row | {"id": "z/always:free", "reasoning": {"mandatory": True}},
        row | {"id": "a/quiet:free", "reasoning": {"mandatory": False}}, row | {"id": "a/old:free"},
    ])
    asked = {}

    def tx(host, path, token, body):
        asked[body["model"]] = body.get("reasoning")
        return 200, {"model": body["model"], "choices": [{"finish_reason": "stop", "message": {"content": "{}"}}]}, {}

    for key in free:
        api = budget(tx, monkeypatch)
        api.free_ids = free
        routing.invoke(api, routing.OR, key, "x", "words")
    off = {"enabled": False}
    assert asked == {"z/brief:free": {"effort": "low"}, "z/always:free": None, "a/quiet:free": off, "a/old:free": off}
    # Their thinking uses up a short answer, so they write only when nobody else can.
    api = api_for(free_ids=free, resources={"openrouter": {"ready": True, "used": 0, "cap": 45}})
    order = []
    while (found := routing.choose(api, [routing.OR], "words", set(), [], set())):
        order.append(found[1])
        api.unavailable = {*api.unavailable, found[1]}
    assert set(order[:2]) == {"a/quiet:free", "a/old:free"} and len(order) == 4
