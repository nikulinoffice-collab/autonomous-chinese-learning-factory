"""The lessons written by Claude, src/acl_factory/lessons, one after another through every local check of the factory. No network.

Each lesson knows only the words of the lessons before it. The reviewer is a stub that agrees.
"""

import json
from functools import lru_cache
from types import SimpleNamespace

import paper
import pytest
from test_one_talk import FREE
from test_starter import BLIND, FINE, OK, reply, tool  # noqa: F401

from acl_factory import order, agents, course_engine, course_map, draft, memory, readings, script_qa, staged, starter, steps, written
from acl_factory.directed import estimate, spoken
from acl_factory.lesson_v2 import TIPS, lesson_script
from acl_factory.timing import natural

LESSONS = [*written.lessons().values()]
TALKS = [x for x in LESSONS if "questions" not in x]  # HSK 1-4: dialogues. HSK 5 and 6 are told as stories, see test_method.py


@pytest.fixture(autouse=True)
def worked_out_once(monkeypatch):
    """Every lesson goes over all the words before it again. What depends on the text alone never changes, so here it is worked out once."""
    read = lru_cache(None)(lambda z, plain=readings.read: tuple(plain(z)))
    monkeypatch.setattr(readings, "read", lambda z: [*read(z)])
    monkeypatch.setattr(agents, "reading", lru_cache(None)(agents.reading))
    monkeypatch.setattr(course_engine, "signature", lru_cache(None)(course_engine.signature))


def plain(line):
    return agents.join_clauses(line).rstrip("。？！")


def made(tool, lesson, history):  # noqa: F811
    first = {"title": lesson["title"], "dialogs": lesson["talks"][0], "words": [list(x) for x in lesson.get("words", {}).items()]}
    rules = {k: lesson[k] for k in ("point", "broken", "grammar", "examples", "homework") if k in lesson}
    blind = [lambda text: BLIND(text, (lesson["broken"],))] if "broken" in lesson else []
    answers, sent = [first, {"dialogs": lesson["talks"][1], "words": first["words"]}, rules, FINE, *blind, OK, OK], []

    def send(path, token, body):
        sent.append(body["messages"][0]["content"])
        return 200, {"model": body["model"], "usage": {"total_tokens": 9}, "choices": [
            {"finish_reason": "stop", "message": {"content": reply(answers, sent[-1])}}]}, {}

    job, _, passed = tool.trial(16, send, list(FREE), history=history)
    if len(answers) == 0:
        sent.pop()  # a long lesson is reviewed in two parts
    return job.data(), sent, passed


def test_the_lessons_follow_the_map_one_by_one():
    assert [x["number"] for x in LESSONS] == list(range(1, len(LESSONS) + 1))


def test_every_written_lesson_is_accepted_unchanged(tool, monkeypatch):  # noqa: F811
    # A model is asked for six words. From HSK 4 on a written lesson brings four or five, see starter.wanted.
    monkeypatch.setattr(starter, "wanted", lambda plan: starter.WORDS)
    history, lines = [], {}
    for lesson in TALKS:
        n = lesson["number"]
        if "new" in lesson:
            # The models are never asked for new words in a repetition, so this one goes in the way the factory takes it.
            with monkeypatch.context() as m:
                m.setattr(written, "seal", lambda lesson: lesson.get("read"))
                job = Job([{"sha": "", **h} for h in history])
                history.append(release(memory.approved(job)[0], job))
            continue
        for module in (starter, draft):
            monkeypatch.setattr(module, "LEAST", min(6, len(lesson.get("words", "sixsix"))))
        data, sent, passed = made(tool, lesson, history)
        # Nothing had to be written again.
        assert passed and len(sent) == 5 + ("broken" in lesson), (n, data["fix"], *(z[z.index('"defects"') :][:700] for z in sent if '"defects":[[' in z or '"defects":{"' in z))
        body = data["body"]
        said = [row for talk in lesson["talks"] for row in talk]
        assert [z for z, _ in body["dialogs"]] == [plain(z) for z, _ in said], n
        assert [e for _, e in body["dialogs"]] == [e for _, e in said], n
        assert [z for z, _ in body["examples"]] == [plain(z) for z, _ in lesson["examples"]], n
        assert not {plain(z) for z, _ in said} & {*lines}, (n, {plain(z) for z, _ in said} & {*lines})
        lines |= {plain(z): n for z, _ in said}

        mem = memory.index(history)
        plan, review = course_engine.prepare(history, mem)
        if plan["kind"] != "learn":
            review = course_engine.select_due(n, mem, 7, {z for z, _ in body["words"]})
        assert plan["goals"] == course_map.lesson(n - 1)["goals"]
        unit = agents.parse(json.dumps(body), review, plan | {"policy": 152}, data.get("marks"))
        blocks = lesson_script(n, unit)
        estimate(blocks)
        assert script_qa.audit(n, blocks, unit)["quiz"] >= 4
        history.append(tool.record(body, history))
        print(n, body["scene"], json.dumps(body["words"], ensure_ascii=False))


@pytest.mark.parametrize("lesson", LESSONS, ids=lambda x: str(x["number"]))
def test_a_grammar_lesson_shows_the_rule_of_the_map(lesson):
    if rule := course_map.lesson(lesson["number"] - 1)["rule"]:
        # A story shows it once, a dialogue lesson in each of its two talks.
        parts = [sum(lesson["talks"], [])] if "questions" in lesson else lesson["talks"]
        assert all(course_map.shown(rule, [z for z, _ in rows]) for rows in (*parts, lesson["examples"]))


class Job:
    """What the production worker gives to memory.approved."""

    def __init__(self, history, **state):
        self.history, self.n, self.marks, self.saved = history, len(history) + 1, [], {}
        self.state = {"draft": None, **state}

    def mark(self, stage):
        self.marks.append(stage)

    def call(self, op, **kw):
        self.saved[op] = kw["value"]
        return {"saved": True}


@pytest.fixture
def factory(monkeypatch):
    """Production without a single model. Asking one fails the test."""
    monkeypatch.setattr(memory, "generate", lambda *a: pytest.fail("a model was asked"))
    monkeypatch.setattr(memory, "lesson_ledger", lambda: None)
    monkeypatch.setattr("acl_factory.art.register", lambda unit: None)  # stroke drawings exist only in the production image
    return monkeypatch


def release(unit, job):
    return {"sha": str(job.n), "record": {
        "introduced": [[w.hanzi, w.pinyin, w.gloss] for w in unit.new], "review": [r.hanzi for r in unit.review],
        "active": [w.hanzi for w in unit.words], "topic": unit.scene, "course": course_engine.evidence(unit, unit.plan)}}


def promised(n, unit, blocks, lines):
    """What the owner asked for on December 25 for every video of the course, not only for the first one."""
    assert any(x.style == "step" and x.of not in unit.new for x in lines), n
    parts = {(x.of, x.text) for x in lines if x.style == "part"}
    assert all((p, c) in parts for p in unit.new if len(p.hanzi) > 1 for c in p.hanzi), n
    # A light word is repeated in a short piece, unless it is a whole clause of its own, like 呀.
    apart = {z for p in unit.sentences for z in steps.pieces(p)}
    assert all(any(x.style == "step" and x.of == p for x in lines) for p in unit.new if steps.light(p) and p.hanzi not in apart), n
    # A single word is asked as "The word for …", never as a bare "To be called.".
    asked = [(a.text, b.phrase) for a, b in zip(lines, lines[1:]) if a.style == "question" and b.phrase in unit.words]
    assert all(text.startswith("The word ") or text[-1] in "?!" for text, _ in asked), (n, asked)
    assert sum("Pinyin, the letters" in x.text for x in lines) == int(n == 1), n
    assert sum("has a neutral tone" in x.text for x in lines) == int(n == 1), n
    for a, b in zip(lines, lines[1:]):
        if a.text != "Now answer for yourself.":
            continue
        if unit.plan["level"] <= 2:
            assert b.hint.startswith("You: 我"), n
        elif unit.plan["level"] == 3:
            assert not b.hint or b.hint.startswith("Key word: "), n
        else:
            assert not b.hint, n
    for x in lines:
        if x.style == "step" and x.of in unit.new and steps.light(x.of):
            assert x.phrase.gloss != x.of.gloss, (n, x.text)
        if x.card and x.hint:
            assert x.card in unit.approved and x.style == "coach", n
    assert "Chinese" in next(x.text for x in blocks[11] if x.text.startswith("Your homework")), n
    end = blocks[11]
    assert any(x.style == "question" and x.gap >= 4 for x in end), n
    assert any(unit.task in x.text for x in end), n
    if n < len(LESSONS):
        assert LESSONS[n]["title"] in end[-2].text, n
    else:
        assert "finished the course" in end[-2].text
    for i in order.of(unit.plan).repeat[:2]:
        last_echo = max(j for j, x in enumerate(blocks[i]) if x.echo)
        assert not any(x.style == "question" for x in blocks[i][:last_echo + 1]), n



def finished(n, unit, blocks):
    """The rules that a finished video meets after the render: in roles.json, in the archive and on the channel."""
    layout = order.of(unit.plan)
    events = natural([[(x, round(spoken(x) * 10)) for x in b] for b in blocks], layout)
    report = script_qa.evidence(n, events, unit)
    assert script_qa.dense(report), (n, report["quiz"], report["first_mandarin"])
    heard = {x.text for *_, x in events if x.phrase and x.style in ("model", "slow", "part")}
    assert {p.hanzi for p in unit.words} <= heard, n
    # The voice repeats its text: one recording cannot have two readings, and the screen shows the one that is heard.
    readings_of = {}
    for *_, x in events:
        if x.phrase:
            assert readings_of.setdefault(steps.recording(x), x.phrase.pinyin) == x.phrase.pinyin, (n, x.text)
    for block in blocks:
        assert sum(order.SAY in x.text for x in block if not x.phrase) <= 1, n  # one command for one step
    # Enough time to say the phrase again.
    assert all(e - t >= t - s for s, t, e, _, x in events if x.phrase and x.gap >= 4), n


def test_the_factory_takes_the_written_lessons_without_a_model(factory):
    factory.setattr(written, "seal", lambda lesson: lesson.get("read"))  # as if the owner had read them all
    paper.install(factory)
    history = []
    for lesson in LESSONS:
        job = Job(history)
        unit, source, trace = memory.approved(job)
        assert (source, trace) == ("claude", ["written by claude", "reviewed by owner"])
        assert unit.scene == lesson["title"] and unit.rule == lesson["grammar"] and unit.task == lesson["homework"]
        said = [row for talk in lesson["talks"] for row in talk] + lesson["examples"]
        assert [(p.hanzi, p.gloss) for p in unit.sentences] == [(plain(z), e) for z, e in said]
        if "words" in lesson:
            assert {p.hanzi: p.gloss for p in unit.words} == lesson["words"]
        # What the database asks of an approval, migration staged_lessons.
        data = job.saved["checkpoint152"]["data"]
        assert job.saved["checkpoint152"]["hash"] == staged.digest(data)
        assert (data["stage"], data["verdict"], data["body"], data["version"]) == ("CP08", "PASS", job.saved["approve"]["body"], job.saved["approve"]["version"])
        assert data["reviewer"] and all(data["reviewer"] not in names for names in data["owners"].values())
        assert data["owners"].keys() == {"words", "dialogs", "grammar"}
        # The next run opens the approved lesson again.
        job.state["draft"] = json.loads(json.dumps(job.saved["approve"]))
        assert memory.approved(job)[0] == unit
        blocks = lesson_script(job.n, unit)
        estimate(blocks, order.of(unit.plan))  # as long as it needs, see test_free_length.py
        checked = script_qa.audit(job.n, blocks, unit)
        assert checked["quiz"] >= 2
        made = release(unit, job)
        # The database refuses a release with another number, migration public_edition.
        assert checked["echo_pairs"] == 10 + len(made["record"]["introduced"]), job.n
        lines = [x for b in blocks for x in b]
        promised(job.n, unit, blocks, lines)
        finished(job.n, unit, blocks)
        if unit.plan["level"] == 1 and len(unit.review) >= 3:
            assert any(x.text.startswith("Which word ") or x.text in TIPS for x in blocks[0]), job.n  # tones, every lesson
        asked = {b.text for a, b in zip(lines, lines[1:]) if a.style == "question" and b.phrase}
        assert {plain(z) for z, _ in lesson.get("recall", ())} <= asked, job.n
        if "questions" in lesson:
            # The whole story is told in Chinese before the first explanation, then twice more.
            told = [x.text for x in lines if x.phrase]
            assert told[1:9] == [plain(z) for z, _ in said[:8]] and all(told.count(plain(z)) >= 3 for z, _ in said[:8]), job.n
        if job.n % 40 == 1 or job.n == len(LESSONS):
            paper.publish(history)  # the whole way to the archive, test_whole_release.py
        history = [*history, made]
    assert course_engine.progression(history)["step"] == len(LESSONS)


def test_the_commas_reach_the_voice(factory):
    from acl_factory import punctuation

    factory.setattr(written, "seal", lambda x: x.get("read"))  # the first lesson waits for the owner
    unit = memory.approved(Job([]))[0]
    assert punctuation.shown(unit.scenes[0][1]) == "我叫王芳，你呢？"


def test_a_lesson_changed_after_owner_read_is_checked_by_offline_audit(factory):
    lesson = {**LESSONS[0], "homework": "Tell a friend how you are"}  # changed after the reading
    factory.setattr(written, "lessons", lambda: {1: lesson})
    job = Job([])
    with pytest.raises(ValueError, match="catalogue audit"):
        memory.approved(job)
    assert job.marks and not job.saved


def test_locked_recovery(factory):
    factory.setattr(memory, "lesson_ledger", lambda: pytest.fail("model ledger"))
    job = Job([])
    unit = memory.approved(job)[0]
    draft = json.loads(json.dumps(job.saved["approve"]))
    assert memory.approved(Job([], draft=draft))[0] == unit
    draft["body"]["dialogs"].pop()
    with pytest.raises(ValueError, match="catalogue draft"):
        memory.approved(Job([], draft=draft))
    factory.setattr(written, "lessons", dict)
    for saved in (None, draft):
        again = Job([], draft=saved)
        with pytest.raises(ValueError, match="catalogue missing"):
            memory.approved(again)
        assert again.marks and not again.saved


def test_a_text_that_did_not_fit_is_not_voiced_again(factory):
    factory.setattr(written, "seal", lambda x: x.get("read"))  # the first lesson waits for the owner
    job = Job([])
    memory.approved(job)
    for issue in ("section overflow 7 -8", "section overflow 3 -8"):
        again = Job([], correction={"prior": job.saved["approve"]["body"], "issue": issue, "attempt": 1})
        with pytest.raises(ValueError, match="written lesson length"):
            memory.approved(again)


def test_a_lesson_nobody_wrote_is_left_to_the_models():
    api = SimpleNamespace(job=None, course_plan={"step": len(LESSONS)})
    assert written.take(len(LESSONS) + 1, api, ()) is None


def test_owner_seal_cannot_override_lock(factory):
    lesson = {**LESSONS[0], "grammar": ""}
    factory.setattr(written, "seal", lambda x: x.get("read"))
    factory.setattr(written, "lessons", lambda: {1: lesson})
    with pytest.raises(ValueError, match="catalogue audit"):
        memory.approved(Job([]))


def test_corrupt_file_does_not_invoke_generation(factory):
    def broken():
        raise ValueError("invalid input")

    factory.setattr(written, "lessons", broken)
    with pytest.raises(ValueError, match="catalogue audit"):
        memory.approved(Job([]))
