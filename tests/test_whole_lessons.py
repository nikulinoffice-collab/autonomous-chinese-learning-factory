"""Would a good writer get through the factory? Lessons 1, 5 and 40 from the first request to the video plan. No network.

The answers are written by Claude for this test, the factory never sees them. The reviewer is a stub that agrees,
so this says nothing about free models. Before December 24 the factory refused lesson 40: a talk about the way to the
shop had to say eight old words that were chosen without looking at its goal.
"""

import json
from unittest.mock import Mock

import pytest
from test_after_trial import HISTORY
from test_map_lessons import course
from test_one_talk import FREE
from test_starter import BLIND, FINE, OK, reply, tool  # noqa: F401

from acl_factory import agents, course_engine, memory, script_qa
from acl_factory.directed import estimate
from acl_factory.lesson_v2 import lesson_script

LESSONS = {
    1: [
        {"title": "How to Greet New People", "dialogs": [
            ["你好，你叫什么？", "Hi, what's your name?"], ["我叫王芳，你呢？", "I'm Wang Fang. And you?"],
            ["我叫李明。", "I'm Li Ming."], ["你好，李明。", "Hello, Li Ming."]], "words": [["休息", "rest"]]},
        {"dialogs": [
            ["王芳，你好吗？", "Wang Fang, how are you?"], ["我很累，你呢？", "I'm really tired. And you?"],
            ["我也很累。", "I'm tired too."], ["休息吧，李明。", "Let's take a break, Li Ming."]], "words": [["休息", "rest"]]},
        {"point": "很", "broken": "安娜累很", "grammar": "Put 很 between a person and how they feel.",
         "examples": [["安娜很累。", "Anna is very tired."], ["汤姆也很好。", "Tom is doing well too."]],
         "homework": "Tell a friend how you feel today"},
    ],
    5: [
        {"title": "How to Introduce Yourself", "dialogs": [
            ["你好，我是李明，你呢？", "Hi, I'm Li Ming. And you?"], ["你好，我是安娜。", "Hi, I'm Anna."],
            ["你是老师吗？", "Are you a teacher?"], ["不是，我是学生。", "No, I'm a student."]]},
        {"dialogs": [
            ["安娜，他是老师吗？", "Anna, is he a teacher?"], ["对，他是我老师。", "Yes, he's my teacher."],
            ["谢谢你，安娜。", "Thank you, Anna."], ["不客气，明天见。", "You're welcome. See you tomorrow."]]},
        {"grammar": "是 links a person with what that person is.",
         "examples": [["她是学生。", "She is a student."], ["我不是老师。", "I'm not a teacher."]],
         "homework": "Tell a friend who you are"},
    ],
    40: [
        {"title": "How to Find a Shop", "dialogs": [
            ["李明，你去哪里？", "Li Ming, where are you going?"], ["我去商店买牛奶。", "I'm going to the shop to buy milk."],
            ["商店里有茶吗？", "Do they have tea at the shop?"], ["有，我们一起去吧。", "Yes, let's go together."]]},
        {"dialogs": [
            ["商店在哪里？", "Where is the shop?"], ["在医院后面。", "It's behind the hospital."],
            ["我们怎么去？", "How do we get there?"], ["坐车去吧，很快。", "Let's go by car. It's quick."]]},
        {"grammar": "在 goes between a thing and the place where it is.",
         "examples": [["我的手机在家里。", "My phone is at home."], ["学校前面有饭店。", "There is a restaurant in front of the school."]],
         "homework": "Ask a friend where two places are"},
    ],
}


def write(tool, number, answers=None, calls=16):  # noqa: F811
    history, mem = course(number - 1, HISTORY)
    blind = [lambda text: BLIND(text, ("安娜累很",))] if number == 1 else []
    answers, sent = [*(answers or LESSONS[number]), FINE, *blind, OK], []

    def send(path, token, body):
        text = body["messages"][0]["content"]
        sent.append(text)
        return 200, {"model": body["model"], "usage": {"total_tokens": 9}, "choices": [
            {"finish_reason": "stop", "message": {"content": reply(answers, text)}}]}, {}

    job, _, passed = tool.trial(calls, send, list(FREE), history=history)
    return job.data(), sent, passed, history


@pytest.mark.parametrize("number", LESSONS)
def test_a_good_lesson_is_accepted_as_it_was_written(tool, number):  # noqa: F811
    data, sent, passed, history = write(tool, number)
    written = LESSONS[number]
    assert passed, data["fix"]
    assert len(sent) == len(written) + 2 + (number == 1)  # nothing was asked twice
    said = [agents.join_clauses(z).rstrip("。？") for x in written[:2] for z, _ in x["dialogs"]]
    assert [z for z, _ in data["body"]["dialogs"]] == said
    # The words of a repetition are known ones, and both the plan and the database want six to eight.
    words = [z for z, _ in data["body"]["words"]]
    taught = {z for x in history for z, *_ in x["record"]["introduced"]}
    assert all(any(z in line for line in said) for z in words)
    if number > 1:
        assert {*words} <= taught and len(words) == len({*words}) in course_engine.RECALLED
    if number == 40:
        assert "商店" in words  # what the lesson is about comes first


@pytest.mark.parametrize("number", LESSONS)
def test_the_video_and_the_next_lesson_follow(tool, number):  # noqa: F811
    data, _, _, history = write(tool, number)
    mem = memory.index(history)
    plan, review = course_engine.prepare(history, mem)
    if number > 1:
        review = course_engine.select_due(number, mem, 7, {z for z, _ in data["body"]["words"]})
    unit = agents.parse(json.dumps(data["body"]), review, plan | {"policy": 152}, data["marks"])
    again = agents.parse(json.dumps(data["body"]), review, unit.plan, data["marks"])  # an approved lesson is opened later
    assert again == unit
    blocks = lesson_script(number, unit)
    estimate(blocks)
    assert script_qa.audit(number, blocks, unit)["quiz"] >= 4
    if number > 1:
        assert unit.plan["focus"] == [w.hanzi for w in unit.words] and not {*unit.plan["focus"]} & {r.hanzi for r in review}
    history.append(tool.record(data["body"], history))
    assert course_engine.progression(history)["step"] == number


def test_the_approved_plan_holds_the_words(tool, monkeypatch):  # noqa: F811
    """What goes to the database and is opened again on the next run."""
    data, _, _, history = write(tool, 40)
    mem = memory.index(history)
    review = course_engine.select_due(40, mem, 7, {z for z, _ in data["body"]["words"]})
    plan, _ = course_engine.prepare(history, mem)
    unit = agents.parse(json.dumps(data["body"]), review, plan | {"policy": 152}, data["marks"])
    for i, x in enumerate(history):
        x["sha"] = str(i)
    job = Mock(n=40, history=history, state={"draft": None})
    monkeypatch.setattr(memory, "lesson_ledger", Mock())
    monkeypatch.setattr(memory, "generate", lambda n, api, first: (unit, "w", ["reviewed by r"]))
    memory.approved(job)
    value = job.call.call_args.kwargs["value"]
    assert value["plan"]["focus"] == [w.hanzi for w in unit.words] and [r[0] for r in value["review"]] == [r.hanzi for r in review]
    job.state["draft"] = json.loads(json.dumps(value))
    assert memory.approved(job)[0] == unit


def test_bad_talks_about_the_same_goal_are_refused(tool):  # noqa: F811
    """Without given words nothing else may slip through. The first one was written by a model on December 24."""
    good = LESSONS[40][0]
    for rows, why in (
        ([["水在商店吗？", "Is there water in the shop?"], ["商店有水。", "The shop has water."], ["咖啡在学校吗？", "Is there coffee at school?"], ["学校有咖啡。", "The school has coffee."]], "EXERCISE"),
        ([["李明，你去哪里？", "Li Ming, where are you going?"], ["我去商店。", "I'm going to the shop."], ["你去哪里？", "Where are you going?"], ["有茶。", "There is tea."]], "ECHO"),
        ([["李明，你去哪里？", "Li Ming, where are you going?"], ["我去商店。", "I'm going to the shop."], ["我去学校。", "I'm going to school."], ["你去吗？", "Are you going?"]], "nobody shows the rule"),
        ([["李明，你去哪里？", "Li Ming, where are you going?"], ["我去图书馆。", "I'm going to the library."], ["图书馆有茶吗？", "Does the library have tea?"], ["有，一起去吧。", "Yes, let's go together."]], "图"),
    ):
        data, sent, passed, _ = write(tool, 40, [{**good, "dialogs": rows}, *[{}] * 9], calls=8)
        assert not passed and "dialogs" not in data["body"] and why in sent[1], sent[1][-900:]


def test_the_way_after_three_useless_drafts(tool):  # noqa: F811
    """The title alone is asked for then. No list of words, the talks still choose them."""
    title, second, rules = LESSONS[40]
    # Two trials: one run of the factory sends five requests at most.
    data, sent, passed, _ = write(tool, 40, [{}, {}, {}, {"title": title["title"]}, {"dialogs": title["dialogs"]}, second, rules], calls=20)
    assert passed, data["fix"]
    assert '{"title":"English"}' in sent[3] and '"words"' not in sent[3].split("Replace placeholders")[1].split(". English uses")[0]
    assert len(data["body"]["words"]) == 8 and "vocab" not in sent[4]


def test_a_refused_title_changes_nothing_else(tool):  # noqa: F811
    no = {"verdict": "FAIL", "issues": [["scene", None, "P1", "natural"], ["words", 0, "P1", "translation"]]}
    data, sent, passed, _ = write(tool, 40, [*LESSONS[40], FINE, no, {"title": "How to Ask the Way"}, OK], calls=20)
    first = [z for x in LESSONS[40][:2] for z, _ in x["dialogs"]]
    assert passed and data["body"]["scene"] == "How to Ask the Way" and "我去商店买牛奶" in sent[5]
    assert [z for z, _ in data["body"]["dialogs"]] == [agents.join_clauses(z).rstrip("。？") for z in first]


def edited(tool, monkeypatch, body, issue, answers):  # noqa: F811
    """The approved lesson 40 comes back because a section is too long for the video."""
    correction = {"prior": body, "issue": issue, "attempt": 1}

    class Budget(tool.gateway.Budget):
        pass

    Budget.correction = property(lambda self: correction, lambda self, value: None)

    class Job(tool.Job):
        def __init__(self):
            super().__init__()
            self.state["previous_owners"] = {k: ["writer"] for k in ("words", "dialogs", "grammar")}

    with monkeypatch.context() as m:
        m.setattr(tool.gateway, "Budget", Budget)
        m.setattr(tool, "Job", Job)
        history, _ = course(39, HISTORY)
        left, sent = [*answers, FINE, OK], []

        def send(path, token, request):
            sent.append(request["messages"][0]["content"])
            return 200, {"model": request["model"], "usage": {"total_tokens": 9}, "choices": [
                {"finish_reason": "stop", "message": {"content": reply(left, sent[-1])}}]}, {}

        job, _, passed = tool.trial(12, send, list(FREE), history=history)
    return job.data(), sent, passed


def test_a_length_edit_of_a_repetition(tool, monkeypatch):  # noqa: F811
    body = write(tool, 40)[0]["body"]
    data, sent, passed = edited(tool, monkeypatch, body, "section overflow 7 -8", [{"dialogs": [["坐车去，很快。", "By car, it's quick."]]}])
    assert passed, (data["fix"], sent[-1])
    changed = [a[0] for a, b in zip(data["body"]["dialogs"], body["dialogs"], strict=True) if a != b]
    assert changed == ["坐车去很快"] and all(any(z in line for line, _ in data["body"]["dialogs"]) for z, _ in data["body"]["words"])
    # A shorter translation of the same word, never another word.
    data, sent, passed = edited(tool, monkeypatch, body, "section overflow 3 -8", [{"words": [["会", "can"]]}, {"words": [["哪里", "where"]]}])
    assert [z for z, _ in data["body"]["words"]] == [z for z, _ in body["words"]], sent[0]


def test_a_talk_written_after_the_grammar_needs_no_old_words(tool):  # noqa: F811
    """The reviewer reads the talks last. A new talk then had to say nearly every word of the refused one."""
    no = {"scenes": [{"happens": "Names.", "bad": []}, {"happens": "Nothing.", "bad": [1, 2, 3, 4]}]}
    new = [["王芳，你好吗？", "Wang Fang, how are you?"], ["我很好，你呢？", "I'm good. And you?"], ["我也很好。", "I'm good too."], ["好，李明。", "Good, Li Ming."]]
    data, sent, passed = write(tool, 1, [*LESSONS[1], no, {"dialogs": new}], calls=20)[:3]
    assert passed, (data["fix"], sent[-1])
    words = {z for z, _ in data["body"]["words"]}
    assert not {"休息", "吧"} & words and "累" in words  # an example still says 累
    assert "Nobody has said" not in sent[4]
