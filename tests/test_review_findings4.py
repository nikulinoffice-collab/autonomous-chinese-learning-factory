"""Findings of the fourth code review, December 24, version 171749e. No network, the answers are written by hand."""

import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from test_after_update import approved  # noqa: F401
from test_draft import ASK
from test_groq_writers import budget
from test_one_talk import FIRST, LARGE, NANO, QWEN, SECOND, SMALL, lesson
from test_starter import BLIND, FINE, OK, ONE, run, tool  # noqa: F401
from test_talk_goals import SAYS

from acl_factory import agents, course_engine, dialogue_generation, memory, model_routing, recovery, section_repair, staged, starter, story

HERE = Path(__file__).parent
PRIOR = {k: v for a in ONE for k, v in a.items() if k in ("scene", "words", "grammar", "examples", "homework")}
PRIOR |= {"dialogs": ONE[1]["dialogs"] + ONE[2]["dialogs"], "words": [[z, starter.GLOSS[z]] for z, _ in PRIOR["words"]]}
OWNERS = {k: ["writer"] for k in ("words", "dialogs", "grammar")}


def first_plan():
    return course_engine.prepare([], {})[0] | {"policy": 152}


def record(data):
    return {"data": data, "hash": staged.digest(data)}


# 1. A lesson that was being written when the factory was updated.
def loaded(*saved):
    api = SimpleNamespace(version="new", smart=True, correction=None, course_plan=first_plan(), history={}, verified=[],
                          job=SimpleNamespace(n=1, state={"step16": True, "work152": [record(x) for x in saved]}))
    return staged.load(api, ())


def saved(tool, **body):  # noqa: F811
    data = json.loads(json.dumps(lesson(tool, [FIRST, SECOND, SAYS, FINE, ASK, OK])[0]))
    data["body"] |= body
    return data | {"version": "old", "stage": "repair", "attempt": 5}


@pytest.mark.parametrize("body", [{"scene": "Saying Ni Hen Hao"}, {"grammar": "Put hen before an adjective."}, {"words": [["长", "long"]]}])
def test_a_saved_lesson_that_no_longer_passes_is_begun_again(tool, body):  # noqa: F811
    old = saved(tool, **body)
    s = loaded(old)
    assert s["body"] == {} and s["version"] == "new" and s["migrated"] and s["attempt"] == 5
    assert not {"verdict", "reviewer", "checked", "candidates", "talk_words"} & {*s} and staged.phase(s) == "words"
    assert old["body"]["scene"] in s["dropped"] and s["profiles"] == old["profiles"]
    # The copy before the last one is still good, so the work goes on from there.
    assert loaded(old, saved(tool))["body"] == saved(tool)["body"]


def test_the_whole_lesson_goes_on_after_an_update(tool):  # noqa: F811
    old, real = saved(tool, scene="Saying Ni Hen Hao"), tool.Job.__init__

    def init(self):
        real(self)
        self.state["work152"] = [record(old)]

    tool.Job.__init__ = init
    data, _, passed = lesson(tool, [FIRST, SECOND, SAYS, FINE, ASK, OK])
    assert passed and data["body"]["scene"] == "How to Say Your Name"


def test_a_finished_text_is_only_reviewed_again(tool):  # noqa: F811
    """The update came between the approval and the voice."""
    s = loaded(saved(tool) | {"stage": "CP08", "verdict": "PASS", "reviewer": "r", "route": "r"})
    assert staged.phase(s) == "review" and s["body"]["scene"] == "How to Say Your Name"
    assert not {"verdict", "reviewer", "route", "checked", "review165"} & {*s}


def test_a_damaged_copy_is_not_overwritten(tool):  # noqa: F811
    api = SimpleNamespace(version="new", smart=True, correction=None, course_plan=first_plan(), history={}, verified=[],
                          job=SimpleNamespace(n=1, state={"step16": True, "work152": [{"data": saved(tool), "hash": "x"}]}))
    with pytest.raises(ValueError, match="incompatible"):
        staged.load(api, ())


# 2. A new translation never brings a new word into finished talks.
def test_only_the_translation_changes(tool, wordsfirst, anygoal):  # noqa: F811
    refuse = {"verdict": "FAIL", "issues": [["words", 3, "P1", "translation"]]}
    data, sent, _ = run(tool, [*ONE, FINE, BLIND, refuse, {"words": [["她", "she"]]}, {"words": [["他", "he, him"]]}, OK], 1, calls=16)
    asked = [x for x in sent if '"replace":{"他"' in x]
    assert len(asked) == 2 and "keep the word" in sent[sent.index(asked[0]) + 1] or "defects" in asked[1]
    assert ["他", "he, him"] in data["body"]["words"] and "她" not in dict(data["body"]["words"])
    assert "copied from open" not in asked[0] and "谢谢他好吗" in asked[0]


def test_a_length_edit_of_a_translation_keeps_the_word():
    api = SimpleNamespace(version="v", smart=True, course_plan=first_plan(), history={}, verified=[], measurements={}, job=SimpleNamespace(n=1, state={"previous_owners": OWNERS}),
                          correction={"prior": PRIOR, "issue": "section overflow 10 -8", "attempt": 1})
    s = staged.load(api, ())
    assert s["fix"].keys() == {"words"}
    text = section_repair.prompt(s, "words", api, "")
    i = next(i for i, r in enumerate(s["slots"]["words"]["words"]) if not r)
    word = PRIOR["words"][i][0]
    other = next(z for z in starter.GLOSS if z not in dict(PRIOR["words"]))
    assert "unchanged" in text and f'"replace":{{"{word}"' in text
    accept = lambda row: section_repair.accept({"words": [row]}, "words", s, api, (), "m", staged.apply_section, staged.normalize)  # noqa: E731
    assert not accept([other, "x"]) and accept([word, "hey"]) and s["body"]["words"][i] == [word, "hey"]


# 3. An approval by the reviewer that approves everything.
def weak_job(draft, **state):
    job = Mock(n=2, state={"draft": draft, "work152": [], **state}, stage="script")
    job.history = []
    return job


def resign(draft, history, **changes):
    draft = {**draft, **changes}
    parts = [draft[k] for k in ("plan", "body", "trace", "source")]
    return draft | {"binding17": memory.binding(2, history, *parts, memory.sealed(draft))}


@pytest.mark.parametrize("trace,checkpoint,again", [
    (["reviewed by " + NANO], {}, True), (["reviewed by openrouter/free"], {"reviewer": agents.identity(NANO)}, True),
    (["reviewed by r"], {"review165": {"passed": [agents.identity(NANO), "r"]}}, True),
    (["reviewed by openrouter/free"], {"reviewer": "r", "review165": {"passed": ["r"]}}, False)])
def test_a_saved_lesson_needs_a_real_reviewer(approved, monkeypatch, trace, checkpoint, again):  # noqa: F811
    history, draft = approved
    draft = resign(draft, history, trace=trace)
    data = {"body": draft["body"], "stage": "CP08", **checkpoint}
    job = weak_job(draft, work152=[record(data)])
    job.history = history
    asked = Mock(return_value=(agents.parse(json.dumps(draft["body"]), (), draft["plan"]), "s", ["reviewed by q"]))
    monkeypatch.setattr(memory, "generate", asked)
    memory.approved(job)
    assert asked.called == again
    assert [c.args[0] for c in job.call.call_args_list] == (["timing", "approve"] if again else [])
    if again:
        # The database lets nobody write while the old approval is there. The text itself is reviewed again.
        assert job.state["draft"]["trace"] == ["reviewed by q"] and job.state["work152"] and asked.call_args.args[1].correction is None


def test_after_two_corrections_a_person_must_look(approved, monkeypatch):  # noqa: F811
    history, draft = approved
    job = weak_job(resign(draft, history, trace=["reviewed by " + NANO]), correction={"attempt": 2, "issue": "section overflow 1 -3"})
    job.history = history
    monkeypatch.setattr(memory, "generate", Mock(side_effect=AssertionError))
    with pytest.raises(ValueError, match="weak review"):
        memory.approved(job)
    assert job.stage == "timing_hold" and not job.call.called


# 4. A lesson from before the update has no "review" and another plan.
@pytest.mark.parametrize("wrong", [False, True])
def test_a_lesson_is_checked_with_its_own_plan(monkeypatch, wrong):
    import zipfile
    from io import BytesIO

    old = json.loads((HERE / "former_edition.json").read_text())[0]
    u = agents.parse(json.dumps(old["body"]), (), old["plan"])
    out = BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        for name in ("script.json", "teaching.json", "review.json", "roles.json", "run.json", "lesson.srt"):
            z.writestr(name, "{}")
    data = out.getvalue()
    store = Mock()
    store.history.return_value = [("01.zip", "2026-12-24")]
    job = recovery.Job(store, dict(history=[], day="2026-12-24", previews=[], pending=recovery.digest(data), keys=[], token="t",
                                   draft={"plan": old["plan"] | {"policy": 152}, "body": old["body"]}))
    job.call, job.preview, job.read = Mock(), Mock(), lambda n: data
    course = course_engine.evidence(u, old["plan"]) | ({"goal": "another"} if wrong else {})
    monkeypatch.setattr(recovery, "validate", lambda *a, **k: {"models": [], "topic": u.scene, "introduced": [[p.hanzi, p.pinyin, p.gloss] for p in u.words],
                                                                "review": [], "active": [], "contextual": [], "course": course})
    if wrong:
        with pytest.raises(ValueError, match="prerequisite"):
            job.run(None)
    else:
        assert job.run(None) == "verified 1"


# 5. Pinyin was the only way to name a Chinese word.
@pytest.mark.parametrize("rule", ["Put hen before an adjective.", "Use ma at the end of a question."])
def test_an_approved_lesson_with_pinyin_opens(rule):
    old = json.loads((HERE / "former_edition.json").read_text())[0]
    body = old["body"] | {"grammar": rule, "scene": "Saying Ni Hen Hao"}
    for plan in (old["plan"], old["plan"] | {"policy": 152}):
        assert agents.parse(json.dumps(body), (), plan).rule == rule
    # A new text still may not have it.
    assert {"grammar", "scene"} <= {*staged.normalize(body, old["plan"], (), {})[1]}


def test_a_length_edit_accepts_what_was_approved_and_nothing_new():
    prior = PRIOR | {"grammar": "Put hen before an adjective."}
    api = SimpleNamespace(correction={"prior": prior}, course_plan=first_plan(), history={}, verified=[])
    s = {"body": dict(prior), "pending": {}, "fix": {}}
    assert staged.apply_section({k: prior[k] for k in ("grammar", "examples", "homework")}, "grammar", s, api, ())
    new = {"grammar": "Put ye before an adjective.", "examples": prior["examples"], "homework": prior["homework"]}
    assert not staged.apply_section(new, "grammar", s, api, ()) and s["fix"]["grammar"][0][0] == "grammar"


# 6. A whole new talk in a length edit gets every check.
BAD = [["你很好", "You are very well."], ["谢谢他", "Thank him."], ["我很好", "I am very well."], ["他好", "He is well."]]


def edited(idx=1):
    api = SimpleNamespace(version="v", smart=True, course_plan=first_plan(), history={}, verified=[], measurements={}, repair_count=4,
                          correction={"prior": PRIOR, "issue": "section overflow 1 -8", "attempt": 1}, job=SimpleNamespace(n=1, state={"previous_owners": OWNERS}))
    return staged.load(api, ()), api


def test_both_talks_of_a_length_edit_can_lose_one_line():
    s, _ = edited()
    s["body"]["dialogs"] = PRIOR["dialogs"]
    s.pop("dialogue_ok")
    dialogue_generation.reopen(s, [["dialogs", 6, "P1", "natural"]])
    assert [bool(r) for r in s["candidates"]["dialog2"]["rows"]] == [True, True, False, True]


def test_a_new_talk_in_a_length_edit_is_checked():
    s, api = edited()
    s.update(split=True, dialogue_ok=0, candidates={"dialog2": dialogue_generation.empty()})
    write = lambda rows: dialogue_generation.accept({"dialogs": rows}, s, api, (), staged.apply_section, "m")  # noqa: E731
    assert not write(BAD) and "NO_REPLY" in str(s["candidates"]["dialog2"]["errors"])
    # One line of the new talk is written again. It is still a new talk.
    s["candidates"] = {"dialog2": dialogue_generation.empty()}
    good = ONE[2]["dialogs"]
    assert not write([good[0], ["", ""], *good[2:]])
    assert s["candidates"]["dialog2"]["rows"].count(None) == 1
    assert not write([["谢谢你", "Thanks."]]) and s["candidates"]["dialog2"]["errors"]


# 7. Two people, two names.
def rows(*lines):
    return [[agents.join_clauses(z).strip("？。！"), e] for z, e in lines]


def test_two_people_have_two_names():
    told = lambda name, e: story.scene(rows(("你好，你叫什么名字？", "Hello, what's your name?"), ("我叫安娜，你呢？", "I'm Anna, and you?"),  # noqa: E731
                                            (f"我是{name}。", e), ("很高兴认识你。", "Nice to meet you.")))
    assert told("安娜", "I'm Anna.")["3"].startswith("SAME_NAME") and not told("汤姆", "I'm Tom.")
    assert not told("安娜的老师", "I'm Anna's teacher.")
    first = rows(("你好，你叫什么？", "Hello, what's your name?"), ("我叫安娜。", "I'm Anna."), ("我叫汤姆。", "I'm Tom."), ("你好！", "Hello!"))
    again = rows(("你好吗？", "How are you?"), ("我很好，你呢？", "I'm fine, and you?"), ("我叫安娜。", "I'm Anna."), ("好。", "Good."))
    assert "SAME_NAME" in str(story.repeated(first, again, False))


# 8. Short reactions are questions by their tone alone.
@pytest.mark.parametrize("z,e", [("真的", "Really?"), ("真的啊", "Really?"), ("这个", "This one?"), ("今天", "Today?"), ("我", "Me?"), ("是吗", "Is that so?")])
def test_a_short_reaction_is_a_question(z, e):
    assert story.unsaid(z, e) is None
    talk = rows(("这是什么？", "What is this?"), ("这是茶。", "This is tea."), ("真的？", "Really?"), ("是，喝吧。", "Yes, have some."))
    assert not story.scene(talk, story.MIN_FIRST)


@pytest.mark.parametrize("z,e", [("你好", "You okay?"), ("你很忙", "Are you busy?"), ("真的好", "Is it really good?"), ("他是老师", "Is he a teacher?")])
def test_a_statement_is_still_no_question(z, e):
    assert story.unsaid(z, e).startswith("NO_QUESTION")


# 9. A short request does not close Groq for the whole talk after it.
@pytest.mark.parametrize("spent,long,passes", [(0, True, True), (2256, False, True), (7000, False, False)])
def test_a_talk_takes_what_is_left_of_the_minute(monkeypatch, spent, long, passes):
    seen, booked = [], [spent]

    def tx(host, path, key, body):
        seen.append(body)
        return 200, {"model": LARGE, "choices": [{"finish_reason": "stop", "message": {"content": "{}"}}]}

    def request(**kw):
        if "wait" in kw:
            return "ok"
        if sum(booked) + kw["units"] > 8000:
            return "quota"
        booked.append(kw["units"])
        return "00000000-0000-0000-0000-000000000001"

    api = budget(tx, monkeypatch, QWEN, LARGE)
    api.ledger.request = request
    api.shape, api.talking, api.room = {"english": ["EN"], "dialogs": [["ZH", "EN"]]}, True, 7500
    if not passes:
        with pytest.raises(model_routing.Denied, match="quota"):
            model_routing.invoke(api, SMALL, LARGE, "JSON " * 480, "dialog2")
        assert not seen and not api.calls
        return
    model_routing.invoke(api, SMALL, LARGE, "JSON " * 480, "dialog2")
    assert not api.blocked and len(seen) == 1 and sum(api.calls.values()) == 1
    assert (seen[0]["max_tokens"] > 4000) == long and seen[0]["reasoning_effort"] == ("medium" if long else "low") and api.output_limit == seen[0]["max_tokens"]


def test_the_new_line_of_an_old_talk_is_judged_alone():
    s, api = edited(2)
    s["split"] = True
    key, c, missing = dialogue_generation.plan(s)
    bad, good = (["我好"], ["我很好"])
    write = lambda z: dialogue_generation.accept({"dialogs": [[*z, "I'm fine."]]}, s, api, (), staged.apply_section, "m")  # noqa: E731
    assert len(missing) == 1 and not write(bad) and "NOT_CHINESE" in str(s["candidates"][key]["errors"])
    assert write(good)
