"""The first lesson is a greeting, the next ones go from easy to hard, and the factory picks the topics itself."""

import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from test_draft import AGAIN, ASK, GRAMMAR, MEET, whole
from test_starter import BLIND, FINE, OK, THREE, run, tool  # noqa: F401

from acl_factory import course_engine, course_map, draft, gateway, model_routing, script_review, section_repair, starter, story

pytestmark = pytest.mark.usefixtures("anygoal")

# Twenty-eight first drafts of three free models, measured on December 23. The sample was about tea and coffee.
MEASURED = json.loads((Path(__file__).parent / "measured_drafts.json").read_text())
DRINKS = [["你喝茶吗", "Do you drink tea?"], ["我不喝茶", "I don't drink tea."], ["你要水吗", "Do you want water?"], ["我要水", "I want water."]]
PLAN = course_engine.prepare([], {})[0]


def zh(x):
    rows = [r[0] if isinstance(r, list) and r else None for r in section_repair.tidy(x)["dialogs"]]
    return rows[:4], rows[4:]


def test_real_drafts_about_drinks_are_no_first_lesson():
    fine = [i for i, x in enumerate(MEASURED, 1) if not starter.off_topic(PLAN, (), *zh(x))]
    assert len(MEASURED) == 28 and fine == [20, 24, 26, 28]  # the four that were about people


@pytest.mark.parametrize("talks", [
    ("你好|你好|你叫什么名字|我叫安娜", "你好吗|我很好|你忙吗|我很忙"), ("你好|你是谁|我是李明|很高兴认识你", "你是老师吗|我不是老师|你呢|我是学生"),
    ("你好吗|我很好|你累吗|我不累", "再见|明天见|你叫王芳吗|我叫王芳"), ("你好|||", "|||")])
def test_all_ways_to_get_to_know_somebody_are_fine(talks):
    assert starter.off_topic(PLAN, (), *(t.split("|") for t in talks)) is None


def test_hello_before_an_order_is_no_greeting():
    talk = "你好我要牛奶|你好我有牛奶|你好我要水|谢谢".split("|")
    assert starter.off_topic(PLAN, (), talk) and not starter.off_topic(PLAN, (), "你好我是安娜|你好李明|我要水|谢谢".split("|"))


def test_a_first_lesson_says_hello():
    talks = "你叫什么|我叫安娜|你是谁|我是李明".split("|"), "你忙吗|我不忙|你累吗|我很累".split("|")
    assert "你好" in starter.off_topic(PLAN, (), *talks)
    assert starter.off_topic(PLAN, ("你",), *talks) is None
    assert starter.off_topic({"closed": True}, (), *talks) is None  # a practice lesson


@pytest.mark.parametrize("title,ok", [
    ("How to Say Hello", True), ("Meeting New People", True), ("How to Introduce Yourself", True), ("How to Ask a Name", True),
    ("How to Ask Someone's Name", True), ("How to Say How You Are", True), ("How to Order Coffee", False), ("Hello", False), ("How to Buy Fruit", False)])
def test_the_title_of_the_first_lesson(title, ok):
    assert (starter.untitled(PLAN, title, ()) is None) == ok
    assert title == "Hello" or starter.untitled(PLAN, title, ("你",)) is None


def test_the_request_says_what_comes_first(tool):  # noqa: F811
    _, sent, _ = run(tool, [{}], 1)
    assert "Lesson 1 for Americans who know no Chinese yet" in sent[0] and '"title"' in sent[0] and '"scene"' not in sent[0]
    # The sample of the measured request is about tea. Told not to copy it, the models did not (36 first talks).
    task = sent[0].replace(sent[0].split("Sample of the method")[1].split("Fill JSON")[0], "")
    assert not any(w in task for w in ("茶", "咖啡", "coffee", "drink", "shop"))
    _, sent, _ = run(tool, [{}], 3)
    assert "first lesson" not in sent[0] and '"goals"' not in sent[0] and all(x in sent[0] for x in course_map.lesson(2)["goals"])


def test_after_the_map_the_writer_finds_the_topic(tool, nomap):  # noqa: F811
    _, sent, _ = run(tool, [{}], 3)
    assert "first lesson" not in sent[0] and "three small next steps" in sent[0] and '"goals"' in sent[0]


def test_a_draft_about_drinks_comes_back_with_the_reason(tool):  # noqa: F811
    drinks = whole(DRINKS, [["你要咖啡吗", "Do you want coffee?"], *DRINKS[1:2], ["水呢", "And water?"], ["不要，谢谢", "No, thank you."]])
    data, sent, passed = run(tool, [drinks, whole(MEET, AGAIN), GRAMMAR, FINE, ASK, OK], 1)
    assert passed and len(sent) == 6 and data["drafts"] == 1
    assert "this is the first lesson, people say 你好" in sent[1].split('"defects"')[1]


@pytest.mark.parametrize("first,second", [(MEET, DRINKS), (DRINKS, MEET)])
def test_the_talk_about_people_stays(tool, first, second, eight):  # noqa: F811
    data, sent, passed = run(tool, [whole(first, second), {"dialogs": DRINKS}, {"dialogs": AGAIN}, GRAMMAR, FINE, ASK, OK], 1)
    assert "write another talk about something else, this is the first lesson" in sent[1]
    assert "FIRST_LESSON" in sent[2] or "UNKNOWN_WORDS" in sent[2] or "NO_ROOM" in sent[2]
    lines = [z for z, _ in data["body"]["dialogs"]]
    assert passed and MEET[2][0].strip("？") in lines and not any("茶" in z for z in lines) and len(sent) == 7


def test_a_rewritten_talk_is_judged_too(tool):  # noqa: F811
    hello = [["你好", "Hello."], ["你好安娜", "Hello, Anna."], ["你好吗", "How are you?"], ["我很好", "I'm fine."]]
    tea = [["你要茶吗", "Do you want tea?"], ["我要茶", "I want tea."], ["茶好吗", "Is the tea good?"], ["茶很好", "The tea is very good."]]
    _, sent, _ = run(tool, [whole(hello, DRINKS), {"dialogs": tea}, {}], 1)
    assert "FIRST_LESSON this is the first lesson" in sent[2]


FIRST_WORDS = ("你", "有", "猫", "吗", "我", "没有", "狗", "呢")  # of the sample


def test_the_sample_shows_what_is_asked():
    """The old one had ten words in one talk while eight were asked for two."""
    rows = [list(r) for r in story.FIRST_EXAMPLE + story.FIRST_AGAIN]
    lines = [z.replace("，", "") for z, _ in rows]
    said = {w for z in lines for w in draft.pieces(z, starter.GLOSS, (), ())}
    assert said - {*starter.NAMES} == set(FIRST_WORDS) and len(FIRST_WORDS) == draft.ASKED and len(set(lines)) == 8
    assert all(len(z) <= PLAN["turn_max"] and not starter.misnamed(z, e) and not story.unsaid(z, e) for z, (_, e) in zip(lines, rows, strict=True))
    assert not draft.missing(FIRST_WORDS, ())
    for k in (0, 4):
        assert "COPIED_SAMPLE" in story.scene([[lines[i], rows[i][1]] for i in range(k, k + 4)], story.MIN_FIRST)["scene"]


def test_the_sample_is_a_good_talk(monkeypatch):
    talks = [[list(r) for r in part] for part in (story.FIRST_EXAMPLE, story.FIRST_AGAIN)]
    monkeypatch.setattr(story, "FIRST_EXAMPLE", ())
    monkeypatch.setattr(story, "FIRST_AGAIN", ())
    assert [story.scene([[z.replace("，", ""), e] for z, e in t], story.MIN_FIRST) for t in talks] == [{}, {}]


def test_the_sample_gets_short_when_much_is_known(tool):  # noqa: F811
    _, sent, _ = run(tool, [{}], 1)
    assert "Sample of the method" in sent[0]
    long = {"fix": {"words": [["dialogs", "x" * 1500]]}, "body": {}}
    api = SimpleNamespace(course_plan=PLAN | {"turn_max": 6}, history={}, verified=[])
    assert "Sample of the method" not in draft.prompt(long, api, "") and '"english"' in draft.prompt(long, api, "")


THIRD = whole(THREE[1]["dialogs"], THREE[2]["dialogs"], THREE[0]["words"], THREE[0]["scene"])
RULE = {k: THREE[3][k] for k in ("point", "broken", "grammar", "homework", "examples")}


def test_a_topic_that_comes_too_early_is_dropped_once(tool, nomap):  # noqa: F811
    """No table says what follows what. The model that did not write the lesson is asked, with the talks."""
    early = {**FINE, "early": True}
    data, sent, passed = run(tool, [THIRD, RULE, early, THIRD, RULE, FINE, lambda t: BLIND(t, ("他咖啡喝",)), OK], 3)
    assert '"early":false' in sent[2] and '"earlier_topics":["How to Greet People","How to Say Your Job"]' in sent[2]
    assert '"topic":"How to Talk About Drinks"' in sent[2] and "你好 你" in sent[2]
    assert '"too_early":"How to Talk About Drinks"' in sent[3] and "Step 3, words:" in sent[3]
    assert '"early"' not in sent[5]  # one new start, then the course goes on
    assert data["dropped"] == ["How to Talk About Drinks"] and data["too_early"] == "How to Talk About Drinks" and passed


def test_the_first_lesson_is_not_asked_about_the_order(tool):  # noqa: F811
    _, sent, passed = run(tool, [whole(MEET, AGAIN), GRAMMAR, FINE, ASK, OK], 1)
    assert passed and '"early"' not in sent[2]


def test_an_answer_without_the_order_is_no_answer():
    state = {"review_step": "talk", "ordered": True}
    with pytest.raises(ValueError, match="early"):
        script_review.expand(json.dumps({"scenes": FINE["scenes"]}), state)
    assert "PASS" in script_review.expand(json.dumps(FINE), state) and "early" not in state
    bad = {"early": True, "scenes": [{"happens": "a", "bad": [2]}] * 2}
    assert "PASS" in script_review.expand(json.dumps(bad), state) and state["early"] is True  # the whole lesson goes anyway


def test_a_length_edit_is_not_asked_about_the_order(tool):  # noqa: F811
    plan = {"closed": True, "starter": {"done": ["How to Say Hello"]}}
    state = {"body": {"dialogs": MEET + AGAIN, "scene": "How to Buy Tea", "words": []}, "owners": {}}
    assert '"early"' not in script_review.single(state, plan, str) and "ordered" not in state
    assert '"early"' in script_review.single(state, plan, str, ("你",)) and state["ordered"]
    assert '"early"' not in script_review.single(state | {"too_early": "x"}, plan, str, ("你",))


def test_the_answer_has_room(tool):  # noqa: F811
    """GPT-OSS 120B needed up to 856 tokens in the measurement, and it thinks before it writes."""
    _, sent, _ = run(tool, [{}], 1)
    assert model_routing.INPUT - len(sent[0].encode()) >= 1150


def test_a_title_about_coffee_is_replaced_by_an_idea(tool):  # noqa: F811
    first = whole(MEET, AGAIN, scene="How to Order Coffee") | {"ideas": "How to Ask a Name", "plan": "Two people ask for a name."}
    data, sent, passed = run(tool, [first, GRAMMAR, FINE, ASK, OK], 1)
    assert passed and len(sent) == 5 and data["body"]["scene"] == "How to Ask a Name"


def test_the_order_is_expected_only_where_it_was_asked():
    state = {"ordered": True, "too_early": "x", "body": {"dialogs": MEET + AGAIN, "scene": "x", "words": []}, "owners": {}}
    script_review.single(state, {"closed": True, "starter": {"done": ["y"]}}, str, ("你",))
    assert script_review.expand(json.dumps({"scenes": FINE["scenes"]}), state)


def test_the_words_first_path_knows_the_first_topic(tool):  # noqa: F811
    """After three useless drafts the words are chosen first. That request forgot the greeting and asked for a scene."""
    _, sent, _ = run(tool, [whole(DRINKS, DRINKS)] * 3 + [{}], 1)
    assert '"open"' in sent[3] and "Topic: this is the first lesson" in sent[3] and '"title":"English"' in sent[3] and '"scene"' not in sent[3]
    _, sent, _ = run(tool, [whole(DRINKS, [["", ""]] * 4)] * 3 + [{}], 3)
    assert "first lesson" not in sent[-1]


def test_earlier_titles_are_sent_once(tool):  # noqa: F811
    _, sent, _ = run(tool, [{}], 3)
    assert sent[0].count("How to Say Your Job") == 1


@pytest.mark.parametrize("error,out", [
    ({"message": "Failed to generate JSON. Please adjust your prompt."}, True), ({"code": "json_validate_failed", "message": "x"}, True), ({"message": "Failed to validate JSON."}, True),
    ({"message": "model not found"}, False), ("text", False), (None, False)])
def test_broken_json_is_told_from_a_bad_request(error, out):
    assert gateway.garbled({"error": error}) is out and not gateway.garbled([])


def groq_lesson(tool, monkeypatch, replies, waits):  # noqa: F811
    """A lesson with Groq alone: replies are answers of the models or errors."""
    asked = []
    monkeypatch.setenv("GROQ_API_KEY", "stub")
    monkeypatch.setattr(tool.time, "sleep", waits.append)

    def send(path, token, body):
        asked.append(body["model"])
        answer = replies.pop(0)
        if isinstance(answer, tuple):
            return answer if len(answer) == 3 else (*answer, {})
        text = answer(body["messages"][0]["content"]) if callable(answer) else answer
        return 200, {"model": body["model"], "usage": {"total_tokens": 9}, "choices": [
            {"finish_reason": "stop", "message": {"content": json.dumps(text, ensure_ascii=False)}}]}, {}

    models = ("qwen/qwen3.8-27b", "openai/gpt-oss-120b", "openai/gpt-oss-20b")
    _, _, passed = tool.trial(12, send, [], groq=models)
    return asked, passed


BROKEN = 400, {"error": {"message": "Failed to generate JSON. Please adjust your prompt."}}
LARGE = "openai/gpt-oss-120b"


def test_broken_json_does_not_send_the_writer_away(tool, monkeypatch):  # noqa: F811
    """Two of thirty measured answers were broken. The next model writes at once, and the first one is not shut out."""
    asked, passed = groq_lesson(tool, monkeypatch, [BROKEN, whole(DRINKS, DRINKS), BROKEN, whole(MEET, AGAIN), GRAMMAR, FINE, ASK, OK], [])
    assert passed and asked[0] == LARGE and asked[1] != LARGE and LARGE in asked[2:5]


def test_a_writer_that_only_breaks_json_rests(tool, monkeypatch):  # noqa: F811
    asked, passed = groq_lesson(tool, monkeypatch, [BROKEN] * 12, [])
    assert not passed and asked.count(LARGE) == 3 and len({*asked}) > 1


def test_a_busy_writer_is_replaced(tool, monkeypatch):  # noqa: F811
    busy = lambda s: (429, {"error": {"message": "rate"}}, {"Retry-After": s})  # noqa: E731
    waits = []
    asked, passed = groq_lesson(tool, monkeypatch, [busy("12.5"), whole(MEET, AGAIN), GRAMMAR, FINE, ASK, OK], waits)
    assert passed and asked[0] == LARGE and asked[1] != LARGE and 13.5 in waits  # only a reviewer who wrote nothing of the lesson is waited for
    for named in ("3600", "soon", "0x1"):  # the day is used up, or nobody knows
        waits = []
        asked, passed = groq_lesson(tool, monkeypatch, [busy(named)], waits)
        assert not passed and asked.count(LARGE) == 1 and all(w > 60 for w in waits)  # the minute of Groq, never the busy writer
