"""One request for each talk, another writer after a failure, no weak reviewer, room to think (December 23). No network.

Every request goes through the real gateway.Budget.generate. The answers are written by hand, so this
proves the way of a lesson through the factory and says nothing about how well a model writes.
"""

import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from test_draft import ASK, GRAMMAR
from test_groq_writers import api_for, budget
from test_starter import FINE, OK, THREE, before, reply, run, tool  # noqa: F401
from test_talk_goals import HOW, NAMES, SAYS

from acl_factory import agents, course_map, dialogue_generation, draft, free_routes, model_routing, staged, starter, story, talk

HERE = Path(__file__).parent
QWEN, LARGE = free_routes.REVIEWERS
SMALL = free_routes.GROQ
SUPER = "nvidia/nemotron-3.5-super-vl:free"
NANO = "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free"
FREE = [f"test/{c}:free" for c in "abcdefgh"]
WORDS = [["什么", "what"], ["名字", "name"]]
FIRST = {"english": ["x"] * 4, "dialogs": NAMES, "words": WORDS, "title": "How to Say Your Name"}
SECOND = {"english": ["x"] * 4, "dialogs": HOW}
BAD = [["李明你好", "Hello, Li Ming."], ["我是李明你呢", "I'm Li Ming, and you?"], ["李明", "Li Ming."], ["你好", "Hello."]]
GOALS = course_map.lesson(0)["goals"]
BROKEN = [NAMES[0], ["", ""], ["", ""], NAMES[3]]


def lesson(tool, answers, calls=16, free=FREE, groq=(), history=()):  # noqa: F811
    """Answers are bodies, functions of the request, or status numbers."""
    answers, sent = list(answers), []

    def send(path, token, body):
        text = body["messages"][0]["content"]
        sent.append(SimpleNamespace(model=body["model"], text=text, body=body))
        if isinstance(answers[0], int):
            return answers.pop(0), {"error": {"message": "stub"}}, {}
        return 200, {"model": body["model"], "usage": {"total_tokens": 9}, "choices": [
            {"finish_reason": "stop", "message": {"content": reply(answers, text)}}]}, {}

    job, _, passed = tool.trial(calls, send, list(free), groq=groq, history=history)
    return job.data(), sent, passed


# One talk in a request.
def test_a_lesson_is_made_of_two_separate_talks(tool):  # noqa: F811
    data, sent, passed = lesson(tool, [FIRST, SECOND, SAYS, FINE, ASK, OK])
    assert passed and len(sent) == 6
    assert "ZH5" not in sent[0].text and GOALS[0] in sent[0].text and '"words"' in sent[0].text
    second = sent[1].text
    assert "later the same day" in second and f"Goal of the talk: {GOALS[1]}" in second and "new everyday words" in second
    assert '["Anna","我叫安娜你呢"]' in second or '["安娜","我叫安娜你呢"]' in second or "我叫安娜" in second
    assert [z for z, _ in data["body"]["dialogs"]] == ["你好你叫什么", "我叫安娜你呢", "我叫汤姆", "你好汤姆", "安娜你好吗", "我很好李明呢", "李明很好", "好"]
    taught = [z for z, _ in data["body"]["words"]]
    assert draft.LEAST <= len(taught) <= draft.MOST and {"你", "叫", "什么", "吗", "很"} <= {*taught}


def test_the_same_two_people_talk_again(tool):  # noqa: F811
    """On screen turns 1 and 3 belong to one person in both talks."""
    _, sent, _ = lesson(tool, [FIRST] + [{}] * 8)
    # Tom asked first and Anna answered.
    assert "Tom 汤姆 says turns 1 and 3, Anna 安娜 says turns 2 and 4" in sent[1].text


def test_later_lessons_work_the_same_way(tool):  # noqa: F811
    third = {"title": THREE[0]["scene"], "goals": ["who is a teacher", "what the other one drinks"], "english": ["x"] * 4,
             "dialogs": THREE[1]["dialogs"], "words": THREE[0]["words"]}
    data, sent, passed = lesson(tool, [third, THREE[2], *THREE[3:], FINE, ASK, OK], history=before(tool, 3))
    assert '"known":"' in sent[0].text and "first lesson" not in sent[0].text and f"at most {talk.FIRST_TALK} new words" in sent[0].text
    goals = course_map.lesson(2)["goals"]  # what the writer wants instead does not count
    assert all(x in sent[0].text for x in goals) and goals[1] in sent[1].text and goals[0] not in sent[1].text and "what the other one drinks" not in sent[1].text
    assert data["body"]["dialogs"][:4] == [[*r] for r in THREE[1]["dialogs"]]


@pytest.mark.parametrize("sample", [talk.TEA, talk.PETS])
def test_the_sample_obeys_the_rules(sample, monkeypatch):
    rows = [["".join(c for c in z if c not in "，。？"), e] for z, e in sample["dialogs"]]
    assert not any(story.unsaid(z, e) for z, e in rows) and all(2 <= len(z) <= 6 for z, _ in rows)
    assert "COPIED_SAMPLE" in story.scene(rows, story.MIN_FIRST)["scene"]
    assert [x.split(": ")[1] for x in sample["english"]] == [e for _, e in rows]
    monkeypatch.setattr(story, "TALK_EXAMPLE", ())
    monkeypatch.setattr(story, "PET_EXAMPLE", ())
    assert story.scene(rows, story.MIN_FIRST) == {}


# Another writer.
def writers(sent, mark="Write one short talk"):
    return [x.model for x in sent if mark in x.text]


def test_after_a_bad_first_talk_another_model_writes(tool):  # noqa: F811
    _, sent, passed = lesson(tool, [FIRST | {"dialogs": HOW}, FIRST | {"dialogs": BROKEN}, SECOND | {"dialogs": NAMES}, SECOND, SAYS, FINE, ASK, OK])
    first = [x.model for x in sent if f"Goal of the talk: {GOALS[0]}" in x.text]
    assert passed and len(first) == 3 and len({*first}) == 3, first


def test_after_a_bad_second_talk_another_model_writes(tool):  # noqa: F811
    bad = SECOND | {"dialogs": BAD}
    data, sent, passed = lesson(tool, [FIRST, bad, bad, SECOND, SAYS, FINE, ASK, OK])
    second = [x.model for x in sent if "later the same day" in x.text]
    assert passed and len(second) == 3 and len({*second}) == 3, second
    assert "tried" not in data or not data["tried"].get("dialog2")  # done, so everybody starts anew


@pytest.mark.parametrize("status", [429, 503])
def test_a_model_that_does_not_answer_is_replaced(tool, monkeypatch, status):  # noqa: F811
    monkeypatch.setenv("GROQ_API_KEY", "stub")
    monkeypatch.setattr(tool.time, "sleep", lambda s: None)
    data, sent, passed = lesson(tool, [status, FIRST, SECOND, SAYS, FINE, ASK, OK], free=[SUPER, *FREE[:2]], groq=[QWEN, LARGE, SMALL])
    assert passed and sent[0].model == LARGE and sent[1].model == SUPER  # the next one in line


def catalogue(*ids):
    return model_routing.catalogue([{"id": i, "pricing": {"prompt": 0, "completion": 0}, "architecture": {"output_modalities": ["text"]},
                                     "supported_parameters": ["max_tokens", "response_format"]} for i in ids])


def line(role, tried):
    api = api_for(QWEN, LARGE, free_ids=catalogue(SUPER, "test/a:free"), tried=tried)
    api.resources = {k: {"ready": True, "used": 0, "cap": 45} for k in ("openrouter", "groq")}
    return agents.identity(model_routing.choose(api, [model_routing.OR, SMALL], role, set(), [])[1])


@pytest.mark.parametrize("role", model_routing.TALKS)
def test_everybody_gets_a_turn(role):
    tried, order = {}, []
    for _ in range(5):
        order.append(name := line(role, tried))
        tried[name] = tried.get(name, 0) + 1
    assert order[:2] == ["gptoss120b", "nemotron35supervl"] and len({*order}) == 5
    assert line(role, tried) == "gptoss120b"  # then from the beginning


def test_a_bare_word_list_is_no_failed_talk(tool):  # noqa: F811
    """After three failed drafts the words come first. Whoever writes them has not failed at a talk."""
    s = {"body": {}, "tried": {"dialog1": {"m": 1}}, "drafts": draft.TRIES}
    api = SimpleNamespace(course_plan={"closed": True, "starter": {}}, smart=True, v161=True, correction=None)
    assert not draft.wanted(s, api)
    data, sent, _ = lesson(tool, [FIRST | {"dialogs": HOW}] * draft.TRIES + [{"title": "How to Say Your Name", "words": WORDS}] + [{}] * 12)
    assert '"open"' in sent[draft.TRIES].text
    assert data["tried"] == {"dialog1": {agents.identity(x.model): 1 for x in sent[: draft.TRIES]}}


# A reviewer that approves everything.
def test_the_weak_reviewer_is_never_asked():
    api = api_for(free_ids=catalogue(NANO))
    api.resources = {"openrouter": {"ready": True, "used": 0, "cap": 45}}
    assert model_routing.choose(api, [model_routing.OR], "review", {"gptoss120b"}, []) is None
    api.free_ids = catalogue(NANO, "test/a:free")
    assert model_routing.choose(api, [model_routing.OR], "review", {"gptoss120b"}, [])[1] == "test/a:free"


def test_a_lesson_never_ends_with_the_weak_reviewer(tool):  # noqa: F811
    _, sent, passed = lesson(tool, [FIRST, SECOND, SAYS, FINE, ASK, OK], free=[NANO, *FREE])
    assert passed and NANO not in [x.model for x in sent if "audit" in x.text or "Talks:" in x.text or "teacher" in x.text]


def test_an_old_approval_of_the_weak_reviewer_does_not_count(tool):  # noqa: F811
    """A lesson that was approved before this rule and has not been voiced yet."""
    data, *_ = lesson(tool, [FIRST, SECOND, SAYS, FINE, ASK, OK])
    for name, enough in (("test", True), (agents.identity(NANO), False)):
        s = json.loads(json.dumps(data)) | {"reviewer": name}
        job = tool.Job()
        job.n = 1
        job.state["work152"] = [{"n": 1, "data": s, "hash": staged.digest(s)}]
        plan = tool.course_engine.prepare([], {})[0] | {"policy": 152}
        api = tool.gateway.Budget(lambda *a: (503, {}, {}))
        api.job, api.version, api.history, api.verified, api.correction, api.course_plan, api.smart = job, "trial", {}, [], None, plan, True
        api.probes = {}
        api.resources, api.free_ids = {"openrouter": {"ready": True, "used": 0, "cap": 45}}, model_routing.Catalogue(["test/a:free"])
        try:
            done = bool(staged.produce(1, api, (), [model_routing.OR]))
        except (ValueError, tool.gateway.Denied):
            done = False
        assert done == enough, name


# Room to think.
def ask(monkeypatch, room, talking=True, model=LARGE, role="dialog2", text="JSON " * 480):
    seen, reserved = [], []

    def tx(host, path, key, body):
        seen.append(body)
        return 200, {"model": model, "choices": [{"finish_reason": "stop", "message": {"content": "{}"}}]}

    api = budget(tx, monkeypatch, QWEN, LARGE)
    reserve = api.ledger.reserve
    api.ledger.reserve = lambda name, units: (reserved.append(units), reserve(name, units))[1]
    api.shape, api.talking, api.room = {"english": ["EN"], "dialogs": [["ZH", "EN"]]}, talking, room
    model_routing.invoke(api, SMALL, model, text, role)
    return seen[0], reserved[0]


@pytest.mark.parametrize("model", [LARGE, SMALL])
@pytest.mark.parametrize("role", model_routing.TALKS)
def test_a_talk_gets_time_when_the_database_allows_it(monkeypatch, model, role):
    body, units = ask(monkeypatch, 7500, model=model, role=role)
    assert body["max_tokens"] >= 4000 and body["reasoning_effort"] == "medium" and 4000 < units <= 7500
    assert body["response_format"]["type"] == "json_schema"


@pytest.mark.parametrize("room,talking,model,role", [
    (4000, True, LARGE, "dialog2"), (7500, False, LARGE, "dialog2"), (7500, False, LARGE, "grammar"), (7500, True, QWEN, "dialog2")])
def test_everything_else_keeps_the_old_limit(monkeypatch, room, talking, model, role):
    body, units = ask(monkeypatch, room, talking, model, role)
    assert units <= 4000 and body["max_tokens"] <= 1600 and body["reasoning_effort"] == ("none" if model == QWEN else "low")


def test_a_long_request_does_not_get_through_by_another_way(monkeypatch):
    api = budget(lambda *a: (200, {}), monkeypatch, QWEN, LARGE)
    with pytest.raises(model_routing.Denied):
        api.generate(SMALL, "JSON", 4400)
    api.roomy = True
    with pytest.raises(model_routing.Denied):
        api.generate(SMALL, "J" * 3000, 4400)  # more than the database would take
    with pytest.raises(model_routing.Denied):
        api.generate(model_routing.OR, "JSON", 4400)


@pytest.mark.parametrize("gate,room", [({"policy": 161, "room": 7500}, 7500), ({"policy": 161}, 4000), ({"policy": 161, "room": "x"}, 4000)])
def test_the_database_names_the_room(tool, monkeypatch, gate, room):  # noqa: F811
    monkeypatch.setenv("GROQ_API_KEY", "stub")
    real = tool.Job.__init__

    def init(self):
        real(self)
        self.state["gate"] = gate

    monkeypatch.setattr(tool.Job, "__init__", init)
    _, sent, passed = lesson(tool, [FIRST, SECOND, SAYS, FINE, ASK, OK], groq=[QWEN, LARGE, SMALL])
    long = [x.body["max_tokens"] > 2500 for x in sent]
    # The minute of Groq is used up after a long request, so another provider writes the second talk.
    assert passed and long == [room == 7500] + [False] * 5


def test_the_form_of_a_talk_is_sent():
    from acl_factory import section_repair

    form = section_repair.schema({"english": ["EN"], "dialogs": [["ZH", "EN"]]})
    assert '"english": {"type": "array", "items": {"type": "string"}}' in json.dumps(form)


def test_an_answer_that_was_cut_off_keeps_its_whole_lines():
    raw = '{"english":["A: Hi.","B: Hi."],"dialogs":[["你好","Hello."],["你好吗","How are you?"],["我'
    assert dialogue_generation.prefix(raw, 4) == [["你好", "Hello."], ["你好吗", "How are you?"]]


_ = GRAMMAR, run  # imported fixtures and samples of the neighbours


# Found on Christmas Eve by sending the real answers of December 23 through the whole factory.
def test_a_name_does_not_make_a_turn_too_long(tool):  # noqa: F811
    """很高兴认识你，安娜 is the best end of the talk, and it was refused as eight characters instead of six."""
    real = json.loads((HERE / "measured_two_talks_medium.json").read_text())[0]["answer"]
    data, sent, _ = lesson(tool, [real, SECOND] + [{}] * 8)
    assert "TOO_LONG" not in sent[1].text and GOALS[1] in sent[1].text
    assert data["body"].get("dialogs", data["pending"].get("dialogs", {}).get("dialogs"))[3][0] == "很高兴认识你安娜"
    plan = {"closed": True, "turn_max": 6}
    known = set("很 高兴 认识 你 我 叫".split())
    assert starter.defect("很高兴认识你王芳", plan, known) is None and starter.defect("我很高兴认识你", plan, known).startswith("TOO_LONG")


def test_the_writer_hears_that_nobody_said_hello(tool):  # noqa: F811
    """Without 你好 in the first talk the second one was refused, and nobody had told its writer."""
    names = [["你叫什么", "What's your name?"], *NAMES[1:3], ["很高兴认识你", "Nice to meet you."]]
    how = [["你怎么样", "How are you?"], ["我很好，你呢？", "I'm good, and you?"], ["我也很好", "I'm good too."], ["好", "Great."]]
    _, sent, _ = lesson(tool, [FIRST | {"dialogs": names}, SECOND | {"dialogs": how}] + [{}] * 8)
    assert "Nobody has said 你好 yet" in sent[1].text and "nobody says 你好" in sent[2].text
    _, sent, _ = lesson(tool, [FIRST] + [{}] * 4)
    assert "Nobody has said 你好" not in sent[1].text


@pytest.mark.parametrize("line,shown", [(None, "the reviewer refused this one"), (5, "the reviewer refused this line")])
def test_after_the_reviewer_refused_a_talk_another_model_writes(tool, line, shown):  # noqa: F811
    refuse = {"verdict": "FAIL", "issues": [["dialogs", line, "P1", "natural"]]}
    data, sent, _ = lesson(tool, [FIRST, SECOND, SAYS, FINE, ASK, refuse] + [{}] * 6)
    wrote, again = {x.model for x in sent[:2]}, next(x for x in sent[6:] if shown in x.text)
    assert again.model not in wrote, (again.model, wrote)


def test_the_trial_is_as_impatient_as_the_factory(tool, monkeypatch):  # noqa: F811
    seen = []
    monkeypatch.setattr(tool.urllib.request, "urlopen", lambda r, timeout: seen.append(timeout) or (_ for _ in ()).throw(OSError()))
    with pytest.raises(OSError):
        tool.fetch("/openai/v1/x", "t", {})
    assert seen == [40]


@pytest.mark.parametrize("given,shown", [
    ("How to Meet", "How to Meet People"), ("How to introduce", "How to Introduce Yourself"), ("How to introduce yourself", "How to Introduce Yourself"),
    ("Ordering tea", "Ordering Tea"), ("How to Ask for Help", "How to Ask for Help"), ("How to Apologize", "How to Apologize"), ("How to say how you are", "How to Say How You Are")])
def test_a_title_is_whole(given, shown):
    plan = {"closed": True, "starter": {}}
    assert draft.title({"title": given}, lambda t: True) == shown and starter.untitled(plan, shown, {"茶": 1}) is None


def test_a_title_that_breaks_off_is_refused():
    plan = {"closed": True, "starter": {}}
    assert "whom or what" in starter.untitled(plan, "How to Order", {"茶": 1}) and draft.title({"title": "How to Order"}, lambda t: True) == "How to Order"


def test_the_real_titles_need_no_second_request(tool):  # noqa: F811
    for name in ("measured_two_talks_medium", "measured_two_talks12", "measured_two_talks"):
        for r in json.loads((HERE / f"{name}.json").read_text()):
            if r["talk"] == 1 and r["answer"]:
                shown = draft.title(r["answer"], lambda t: True)
                assert starter.untitled({"closed": True, "starter": {}}, shown, ()) is None, shown


@pytest.mark.parametrize("free,second", [([SUPER, *FREE[:2]], SUPER), ([], LARGE)])
def test_the_minute_of_groq_decides_who_writes_the_second_talk(tool, monkeypatch, free, second):  # noqa: F811
    """The database books 8000 units a minute. A talk with room to think takes nearly all of them."""
    waits = []
    monkeypatch.setenv("GROQ_API_KEY", "stub")
    monkeypatch.setattr(tool.time, "sleep", waits.append)
    _, sent, passed = lesson(tool, [FIRST, SECOND, SAYS, FINE, ASK, OK], free=free, groq=[QWEN, LARGE, SMALL])
    assert passed and [x.model for x in sent[:2]] == [LARGE, second] and bool(waits) == (not free)
