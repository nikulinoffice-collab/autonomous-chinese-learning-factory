"""Where the requests of one lesson went in the trial of December 24: three of twelve to models that were full, and one talk
to the best writer without time to think. No network."""

import time

import pytest
from test_groq_writers import LARGE, QWEN, api_for
from test_one_talk import FREE
from test_staged import data, execute  # noqa: F401
from test_starter import BLIND, FINE, OK, reply, tool  # noqa: F401
from test_step161 import job
from test_trial_groq import SMALL, groq  # noqa: F401
from test_whole_lessons import LESSONS

from acl_factory import free_routes, gateway, model_routing

def full(n, ago=0, model="gemma431bit", role="dialog1"):
    return [{"sent": True, "model": model, "role": role, "provider": "openrouter", "code": "quota", "scope": "model",
             "http_status": 429, "epoch": time.time() - ago}] * n


@pytest.mark.parametrize("n,rests", [(1, 3600), (2, 14400), (3, 86400), (9, 86400)])
def test_a_crowded_model_is_left_alone(n, rests):
    ask = lambda ago, role="grammar": free_routes.weight(full(n, ago), role, "gemma431bit", "openrouter")  # noqa: E731
    assert ask(0) is None and ask(rests - 60) is None and ask(rests - 60, "dialog2") is None
    assert ask(rests + 60) is not None
    assert free_routes.weight(full(n), "dialog1", "particle1", "openrouter") is not None


def test_an_answer_ends_the_rest():
    events = [*full(4), {**full(1)[0], "code": "valid", "scope": None, "http_status": 200}]
    assert free_routes.weight(events, "dialog1", "gemma431bit", "openrouter") is not None


def lesson(groq, monkeypatch, calls=16):  # noqa: F811
    """Lesson 1 with everybody ready to write well. Only the minute of Groq is short, as it is."""
    now, sent = [time.time()], []
    monkeypatch.setattr(groq.time, "time", lambda: now[0])
    monkeypatch.setattr(groq.time, "sleep", lambda s: now.__setitem__(0, now[0] + s + 1))
    answers = [*LESSONS[1], FINE]

    def send(path, token, body):
        text = body["messages"][0]["content"]
        sent.append((body["model"], body["max_tokens"], body.get("reasoning_effort")))
        out = answers[0] if answers else OK
        if "strict Mandarin teacher" in text:
            out = BLIND(text, ("安娜累很",))
        elif answers:
            answers.pop(0)
        return 200, {"model": body["model"], "usage": {"total_tokens": 9}, "choices": [
            {"finish_reason": "stop", "message": {"content": reply([out], text)}}]}, {}

    job, used, passed = groq.trial(calls, send, list(FREE), groq=[QWEN, LARGE, SMALL])
    return job, sent, passed


def test_a_talk_waits_for_the_best_writer(groq, monkeypatch):  # noqa: F811
    """Both talks come from GPT-OSS 120B with time to think, and no request goes to a model nobody knows."""
    job, sent, passed = lesson(groq, monkeypatch)
    assert passed, job.data().get("fix")
    assert sent[:2] == [(LARGE, 4400, "medium")] * 2
    assert not {m for m, *_ in sent} & {*FREE} and len(sent) == 6


def test_nobody_waits_forever(data, monkeypatch):  # noqa: F811
    """After a quarter of an hour the next model writes: the factory depends on no single one."""
    def deny(self, route, *a):
        raise gateway.Denied("quota")

    monkeypatch.setattr(model_routing, "choose", lambda api, *a: (model_routing.OR, "test/a:free") if LARGE in api.unavailable else (free_routes.GROQ, LARGE))
    monkeypatch.setattr(gateway.Budget, "generate", deny)
    j = job()
    now = [time.time()]
    monkeypatch.setattr(time, "time", lambda: now[0])
    tries = []
    for _ in range(3):
        before = len(j.state["performance"])
        with pytest.raises(ValueError, match="capacity"):
            execute(j, [])
        tries.append(len(j.state["performance"]) - before)
        now[0] += free_routes.PATIENCE / 2 + 120
    assert tries[0] == tries[1] == 1 and tries[2] > 1


def test_no_short_answer_while_the_lesson_can_wait():
    asked = []
    api = api_for(QWEN, LARGE, talking=True, room=model_routing.ROOM, patient=True, tried={}, models={})
    api.generate = lambda route, text, limit: asked.append(limit) or (_ for _ in ()).throw(gateway.Denied("quota"))
    for patient, count in ((True, 1), (False, 2)):
        asked.clear()
        api.patient = patient
        with pytest.raises(gateway.Denied):
            model_routing.invoke(api, free_routes.GROQ, LARGE, "x", "dialog1")
        assert len(asked) == count and asked[0] == 4400
