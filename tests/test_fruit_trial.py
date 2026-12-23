"""The trial of December 23 about buying fruit: eleven requests, no lesson. Its real slips must not cost requests again."""

import json

import pytest
from test_draft import AGAIN, ASK, GRAMMAR, MEET, whole
from test_groq_writers import LARGE, budget
from test_starter import BLIND, FINE, OK, run, tool  # noqa: F401

from acl_factory import agents, course_engine, free_routes, lesson_v2, model_routing, script_qa, section_repair, story

pytestmark = pytest.mark.usefixtures("anygoal")

SHOP = [["你好", "Hi."], ["我要苹果", "I want an apple."], ["多少 钱", "How much is it?"], ["二块", "Two yuan."]]
TEA = [["茶多少钱", "How much is the tea?"], ["茶 二块", "The tea is two yuan."], ["我 要 茶", "I'll have the tea."], ["二块钱", "Two yuan, please."]]
NONSENSE = [["李明要苹果", "Li Ming wants apples."], ["王芳多少钱", "Wang Fang, how much?"], ["二块钱钱", "Two yuan of money."], ["你好，李明", "Hello, Li Ming."]]
LISTED = [["你好", "hello"], ["我要", "I want"], ["苹果", "apple"], ["多少钱", "how much"], ["二块", "two yuan"], ["茶", "tea"]]
RULE = {"point": "要", "grammar": "要 comes directly before the thing wanted.", "broken": "要 我 二块 苹果", "homework": "Ask the price of an apple",
        "examples": [["我要二块苹果", "I want two yuan of apples."], ["我要二块茶", "I want two yuan of tea."]]}
WRONG = lambda t: BLIND(t, ("要我两块苹果", "要我二块苹果"))  # noqa: E731


def test_the_whole_lesson_passes_in_five_requests(tool, anytopic):  # noqa: F811
    """Its words were heard three times. That was refused after the grammar, and both talks were written again."""
    data, sent, passed = run(tool, [whole(SHOP, TEA, LISTED, "How to Buy Fruit"), RULE, FINE, WRONG, OK], 1)
    assert passed and len(sent) == 5
    lines = [z for z, _ in data["body"]["dialogs"]]
    assert lines[2:4] == ["多少钱", "两块"] and lines[5:7] == ["茶两块", "我要茶"]
    assert not any("二" in z for k in ("words", "dialogs", "examples") for z, _ in data["body"][k])


def test_the_lesson_of_the_trial_has_enough_words_to_listen_for():
    """Only 多少 and 钱 were rare in it, the others were heard three times. Five are allowed, two are added."""
    body = {"words": [["你好", "hello"], ["我", "I"], ["要", "want"], ["苹果", "apple"], ["多少", "how much"], ["钱", "money"], ["两块", "two yuan"]],
            "scene": "How to Buy Fruit", "grammar": RULE["grammar"], "homework": RULE["homework"],
            "dialogs": [["你好", "Hi."], ["我要苹果", "I want an apple."], ["多少钱", "How much is it?"], ["两块", "Two yuan."],
                        ["李明要苹果", "Li Ming wants apples."], ["王芳多少钱", "Wang Fang, how much?"], ["两块钱", "Two yuan."], ["你好李明", "Hello, Li Ming."]],
            "examples": [["我要两块苹果", "I want two yuan of apples."], ["我要两块", "I want two yuan."]]}
    plan, review = course_engine.prepare([], {})
    unit = agents.parse(json.dumps(body), review, plan | {"policy": 152})
    script_qa.audit(1, lesson_v2.lesson_script(1, unit), unit)


def test_the_strange_second_talk_is_refused_with_reasons(tool, anytopic):  # noqa: F811
    data, sent, passed = run(tool, [whole(SHOP, NONSENSE, LISTED, "How to Buy Fruit"), {"dialogs": TEA}, RULE, FINE, WRONG, OK], 1)
    assert "钱钱 is no word" in sent[1] and "LATE_GREETING" in sent[1]


def test_a_copied_example_is_named(tool):  # noqa: F811
    copied = {**GRAMMAR, "examples": [["我叫王芳。", "My name is Wang Fang."], GRAMMAR["examples"][1]], "broken": "你什么叫"}
    _, sent, passed = run(tool, [whole(MEET, AGAIN), copied, {"examples": [["我叫安娜 My name is Anna."]]}, FINE, lambda t: BLIND(t, ("你什么叫",)), OK], 1)
    assert "我叫王芳 is already in the lesson, write a new sentence" in sent[2]
    # A pair written as one text is still a pair.
    _, _, passed = run(tool, [whole(MEET, AGAIN), copied, {"examples": ["我 叫 安娜。 My name is Anna."]}, FINE, lambda t: BLIND(t, ("你什么叫",)), OK], 1)
    assert passed


@pytest.mark.parametrize("why,text", [("pair", "two texts"), ("hanzi characters", "only simplified Hanzi"), ("hanzi length", "2-6 Hanzi"), ("anything", "anything")])
def test_other_example_faults_are_explained(why, text):
    plan = course_engine.prepare([], {})[0]
    assert text in section_repair.row_fault(why, ["x"], plan) and text in section_repair.row_fault(why, None, plan)


@pytest.mark.parametrize("raw,out", [
    ("我 要 苹果", "我要苹果"), ("你好， 我要茶", "你好，我要茶"), ("二块", "两块"), ("我要二个苹果", "我要两个苹果"), ("二点半", "两点半"),
    ("第二个", "第二个"), ("十二块", "十二块"), ("二十块", "二十块"), ("二点五", "二点五"), ("二点二十", "两点二十"), ("二月", "二月"), ("星期二", "星期二"), ("一百二", "一百二")])
def test_small_slips_are_mended(raw, out):
    assert section_repair.tidy({"dialogs": [[raw, "x y"]]}) == {"dialogs": [[out, "x y"]]}


def test_mending_touches_nothing_else():
    odd = {"dialogs": [None, "hello", ["我要"], [1, 2], {"a": 1}], "words": "x", "broken": "我 要二个", "grammar": "多少 goes before 钱", "point": "两"}
    assert section_repair.tidy(odd) == {**odd, "broken": "我要二个"}  # here 二个 is the mistake to find
    assert section_repair.tidy({"broken": "二块要 我", "point": "要"})["broken"] == "两块要我"


@pytest.mark.parametrize("z,e,bad", [
    ("两块钱钱", "Two yuan.", True), ("王芳多少钱", "How much is Wang Fang?", True), ("王芳多少钱", "Wang Fang, how much is it?", False),
    ("谢谢妈妈", "Thanks, Mom.", False), ("我要茶茶很好", "I want tea, tea is good.", False), ("你要茶茶吗", "Do you want tea?", True), ("我看看", "Let me see.", False), ("奶奶喝茶", "Grandma drinks tea.", False), ("苹果多少钱", "How much are the apples?", False)])
def test_what_no_native_says(z, e, bad):
    assert bool(story.unsaid(z, e)) == bad


def test_an_example_is_checked_like_a_talk(tool, anytopic):  # noqa: F811
    bad = {**RULE, "examples": [["我要二块钱钱", "I want two yuan."], RULE["examples"][1]], "broken": "要我二块茶"}
    _, sent, _ = run(tool, [whole(SHOP, TEA, LISTED, "How to Buy Fruit"), bad, {"examples": [RULE["examples"][0]]}, FINE, WRONG, OK], 1)
    assert "钱钱 is no word" in sent[2]


@pytest.mark.parametrize("rows,late", [
    ((["李明要茶", "Li Ming wants tea."], ["茶多少钱", "How much is the tea?"], ["两块", "Two yuan."], ["你好李明", "Hello, Li Ming."]), True),
    ((["你是谁", "Who are you?"], ["你好吗", "How are you?"], ["我是李明", "I'm Li Ming."], ["你好李明", "Hello, Li Ming."]), False),
    ((["你好", "Hi."], ["你好吗", "How are you?"], ["这是我朋友李明", "This is my friend Li Ming."], ["你好李明", "Hello, Li Ming."]), False)])
def test_hello_at_the_end_needs_a_name_just_told(rows, late):
    assert story.late_greeting(rows) == late


def test_a_lesson_refused_as_a_whole_tells_the_reason(tool, monkeypatch):  # noqa: F811
    real, count = lesson_v2.lesson_script, []

    def once(*a, **k):
        count.append(1)
        if len(count) == 1:
            raise ValueError("three new words must be heard only inside longer sentences")
        return real(*a, **k)

    monkeypatch.setattr(lesson_v2, "lesson_script", once)
    _, sent, _ = run(tool, [whole(MEET, AGAIN), GRAMMAR, {"dialogs": MEET}, {"dialogs": AGAIN}, FINE, ASK, OK], 1)
    assert "three new words must be heard" in sent[2] and '"ZH4"' in sent[2]


@pytest.mark.parametrize("role,size,limit", [("words", 2300, 1200), ("words", 2944, 800), ("dialog1", 1800, 800)])
def test_the_thinking_writer_gets_room_for_a_draft(monkeypatch, role, size, limit):
    seen = []

    def tx(host, path, key, body):
        seen.append(body["max_tokens"])
        return 200, {"model": LARGE, "choices": [{"finish_reason": "stop", "message": {"content": "{}"}}]}

    api = budget(tx, monkeypatch, LARGE, free_routes.REVIEWERS[0])
    model_routing.invoke(api, free_routes.GROQ, LARGE, "J" * size, role)
    assert seen == [limit]


@pytest.mark.parametrize("size,kind", [(1500, "json_schema"), (2300, "json_object")])
def test_a_long_draft_is_still_asked_as_json(monkeypatch, size, kind):
    seen = []

    def tx(host, path, key, body):
        seen.append(body["response_format"]["type"])
        return 200, {"model": LARGE, "choices": [{"finish_reason": "stop", "message": {"content": "{}"}}]}

    api = budget(tx, monkeypatch, LARGE, free_routes.REVIEWERS[0])
    api.shape = {"scene": "English", "dialogs": [["ZH", "EN"]] * 8, "words": [["ZH", "EN"]] * 6}
    model_routing.invoke(api, free_routes.GROQ, LARGE, "J" * size, "words")
    assert seen == [kind]
