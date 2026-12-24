"""The plan of December 23: simplified characters, one name for one person, a goal for each talk."""

import json
import re
from pathlib import Path

import pytest
from test_draft import ASK, GRAMMAR, whole
from test_review_findings2 import talk_state
from test_starter import FINE, OK, run, tool  # noqa: F401

from acl_factory import course_map, dialogue_generation, draft, repair, script_review, starter, story

HERE = Path(__file__).parent
MEASURED = json.loads((HERE / "measured_first_lesson.json").read_text())
OLDER = [*json.loads((HERE / "measured_drafts.json").read_text()), *json.loads((HERE / "real_drafts.json").read_text())]
NAMES = [["你好！你叫什么？", "Hello! What's your name?"], ["我叫安娜，你呢？", "My name is Anna, and you?"], ["我叫汤姆。", "My name is Tom."], ["你好，汤姆！", "Hello, Tom!"]]
HOW = [["安娜，你好吗？", "Anna, how are you?"], ["我很好。李明呢？", "I'm fine. How about Li Ming?"], ["李明很好。", "Li Ming is fine."], ["好！", "Good!"]]
SAYS = GRAMMAR | {"examples": [["我叫李明", "My name is Li Ming."], ["你叫安娜", "Your name is Anna."]]}
FIRST = course_map.lesson(0)["goals"]
GOALS = ["Two people learn each other's names", "Tom asks how Anna is"]


def rows(draft_, talk):
    lines = repair.decode(json.dumps(draft_))["dialogs"][4 * talk : 4 * talk + 4]
    return [["".join(re.findall("[一-鿿]", z)), en] for z, en in lines]


# 1. Traditional characters.
def test_traditional_characters_become_simplified():
    raw = '{"dialogs":[["你叫什麼名字？","What?"],["很高興認識妳","x"],["你叫什麽","x"]],"words":[["\\u8aaa","say"]],"grammar":"甚麼 asks","n":[1,null,true]}'
    assert repair.decode(raw) == {"dialogs": [["你叫什么名字？", "What?"], ["很高兴认识你", "x"], ["你叫什么", "x"]], "words": [["说", "say"]],
                                  "grammar": "什么 asks", "n": [1, None, True]}
    # A cut answer goes another way.
    assert dialogue_generation.prefix('{"dialogs":[["你叫什麼","What?"],["我', 4) == [["你叫什么", "What?"]]


def test_simplified_text_stays_as_it_is():
    from acl_factory import curriculum

    text = "".join([*starter.GLOSS, *starter.NAMES, "著名 乾隆 瞭望 只 后来 干杯 面 里 台"])
    assert repair.simplify(text) == text
    course = json.dumps([str(x) for x in vars(curriculum).values()], ensure_ascii=False)
    assert repair.simplify(course) == course
    changed = [i for i, d in enumerate(MEASURED, 1) if repair.simplify(json.dumps(d, ensure_ascii=False)) != json.dumps(d, ensure_ascii=False)]
    assert changed == [1, 7, 8, 9, 10]  # the tenth writes 哪儿, see test_review_findings5.py
    for d in OLDER:
        assert repair.simplify(d) == json.loads(json.dumps(d, ensure_ascii=False).replace("哪儿", "哪里"))


def test_a_talk_in_traditional_characters_is_accepted(tool):  # noqa: F811
    old = json.loads(json.dumps(whole(NAMES, HOW), ensure_ascii=False).replace("什么", "什麼"))
    data, sent, passed = run(tool, [old, SAYS, FINE, ASK, OK], 1)
    assert passed and len(sent) == 5 and data["body"]["dialogs"][0][0] == "你好你叫什么"


# 2. One person, one name.
def test_measured_talks_with_wrong_names_are_refused():
    assert {"3", "4"} == set(story.scene(rows(MEASURED[1], 1), 9))
    assert {"2", "3"} == set(story.scene(rows(MEASURED[0], 1), 9))
    assert "TWO_NAMES" in story.scene(rows(MEASURED[4], 1), 9)["4"]
    for talk in (0, 1):
        assert any("NOT_CHINESE" in x for x in story.scene(rows(MEASURED[5], talk), 9).values())


def test_names_are_no_trouble_in_other_real_drafts():
    found = []
    for i, d in enumerate(OLDER):
        if not isinstance(d, dict):
            continue
        for k in (0, 4):
            part = [r for r in (d.get("dialogs") or [])[k : k + 4] if isinstance(r, list) and len(r) == 2]
            if len(part) == 4 and all(isinstance(x, str) for r in part for x in r):
                found += [(i, k) for e in story.scene(part, 9).values() if "TWO_NAMES" in e or "after 叫" in e]
    # 你好，我吗 / 不是，我是安娜 / 你是李明吗 / 是，我是李明 and one more like it. The others have no such mistake.
    assert found == [(25, 0), (27, 0)]


@pytest.mark.parametrize("z,en,bad", [
    ("我叫", "I am called.", True), ("你叫吗", "Are you called?", True), ("我叫你呢", "I'm called, and you?", True), ("你叫谁呢", "What is your name?", True),
    ("你叫什么", "What is your name?", False), ("我叫安娜", "My name is Anna.", False), ("你叫安娜吗", "Is your name Anna?", False),
    ("你叫谁", "Who are you calling?", False), ("我叫车", "I'll call a car.", False), ("他叫什么呢", "What is his name?", False),
])
def test_a_name_follows(z, en, bad):
    assert bool(story.unsaid(z, en)) == bad


def test_a_person_may_speak_about_others():
    assert not story.scene([["你叫什么", "What's your name?"], ["我叫安娜", "My name is Anna."], ["我叫汤姆", "My name is Tom."], ["你好汤姆", "Hello, Tom."]], 9)
    assert not story.scene([["我叫安娜你呢", "I'm Anna, and you?"], ["我叫汤姆", "My name is Tom."], ["很高兴认识你", "Nice to meet you."], ["你好安娜", "Hello, Anna."]], 9)


@pytest.mark.parametrize("second,bad", [
    ([["你叫什么名字", "What's your name?"], ["我叫安娜", "I'm Anna."], ["你好吗", "How are you?"], ["我很好", "I'm fine."]], {"1", "2"}),  # both names were told
    ([["你好吗", "How are you?"], ["我很好", "I'm fine."], ["你叫汤姆吗", "Is your name Tom?"], ["是的", "Yes."]], {"3", "4"}),
    ([["安娜你叫什么", "Anna, what's your name?"], ["我叫安娜", "I'm Anna."], ["你叫什么", "And your name?"], ["我叫汤姆", "I'm Tom."]], {"scene"}),
    ([["安娜你好吗", "Anna, how are you?"], ["我很好", "I'm fine."], ["李明叫什么", "What's his name?"], ["我不知道", "I don't know."]], set()),
])
def test_nobody_asks_again_for_a_name(second, bad):
    first = [r[:1] for r in NAMES]
    assert set(story.repeated(first, second)) == bad


def test_a_name_that_was_not_told_may_be_asked_later():
    first = [["你叫什么"], ["我叫安娜"], ["你好安娜"], ["你好"]]
    later = lambda name: [["你叫什么名字", "x"], ["我叫" + name, "x"], ["你好吗", "x"], ["我很好", "x"]]  # noqa: E731
    assert set(story.repeated(first, later("安娜"))) == {"1", "2"}
    assert set(story.repeated(first, later("汤姆"))) == {"1", "2"}  # the same face on screen was Anna
    other = [["你好吗", "x"], ["我很好，你叫什么", "x"], ["我叫汤姆", "x"], ["你好", "x"]]
    assert not story.repeated(first, other)


# 3. Every talk has a goal of its own.
def test_a_second_talk_asks_something_new():
    first = [["你有猫吗"], ["我没有猫"], ["狗呢"], ["我有狗"]]
    same = [["安娜，你有猫吗", "x"], ["没有，你呢", "x"], ["我有猫", "x"], ["很好", "x"]]
    assert "SAME_QUESTION" in story.repeated(first, same)["scene"] and "你有猫吗" in story.repeated(first, same)["scene"]
    same[2] = ["猫在哪里", "x"]
    assert not story.repeated(first, same)
    assert not story.repeated(first, [["王芳有猫吗", "x"], ["王芳有狗", "x"], ["李明呢", "x"], ["李明有猫", "x"]])  # about other people
    assert not story.repeated(first, [["我去商店", "x"], ["我也去", "x"], ["走吧", "x"], ["好", "x"]])


def test_the_goals_of_the_first_lesson_are_given(tool):  # noqa: F811
    data, sent, passed = run(tool, [whole(NAMES, HOW), SAYS, FINE, ASK, OK], 1)
    assert passed and len(sent) == 5 and FIRST[0] in sent[0] and FIRST[1] not in sent[0] and '"goals"' not in sent[0]
    assert [z for z, _ in data["body"]["words"]] == ["你好", "你", "叫", "什么", "我", "呢", "好", "吗", "很"]


def test_after_the_map_the_goals_come_from_the_title(tool, anytopic, nomap):  # noqa: F811
    data, sent, passed = run(tool, [whole(NAMES, HOW) | {"goals": GOALS}, SAYS, FINE, ASK, OK], 1)
    assert passed and data["goals"] == GOALS and not any(x in sent[0] for x in FIRST) and "goals: " in sent[0]
    shape = sent[0].split("Fill JSON only: ")[1]
    assert shape.index('"title"') < shape.index('"goals"') < shape.index('"talk_a"') and '"plan"' not in shape


@pytest.mark.parametrize("goals,kept", [
    (["a cat", "a dog"], ["a cat", "a dog"]), ({"talk 1": "a cat", "talk 2": "a dog"}, ["a cat", "a dog"]), (["a cat", "A cat "], None), (["a cat"], None),
    ("a cat", None), (["a cat", 5], None), (["猫", "狗"], None), (["a cat", "b" * 400], None), (None, None),
])
def test_only_two_different_goals_count(goals, kept):
    assert draft.goals({"goals": goals}) == kept


def test_a_repaired_talk_keeps_its_goal():
    s, plan, _ = talk_state("你 有 猫 吗 我 没有 狗 呢", ["你有猫吗", "我没有猫", "狗呢", "我有狗"])
    plan["starter"]["done"] = ["x"]
    s["goals"] = ["does Tom have a cat", "what is the dog called"]
    text = dialogue_generation.prompt(s, plan, {"茶": 1})
    assert 'Goal of every talk: what is the dog called.' in text and s["goals"][0] not in text
    s["candidates"]["dialog2"]["rows"][0] = ["狗呢", "x"]  # one line of it
    assert '"goal":"what is the dog called"' in dialogue_generation.prompt(s, plan, {"茶": 1})
    del s["goals"]  # the words were chosen first
    s["candidates"]["dialog2"]["rows"][0] = None
    text = dialogue_generation.prompt(s, plan, {"茶": 1})
    assert "Goal of every talk: what the title promises, part 2." in text
    s["goals"] = GOALS
    text = dialogue_generation.prompt(s, plan | {"goals": FIRST}, {"茶": 1})
    assert f"Goal of every talk: {FIRST[1]}." in text and GOALS[1] not in text  # the map goes first


def test_the_first_lesson_asks_for_names_then_how_they_are():
    p = {"starter": {}, "goals": FIRST}
    names = ["你叫什么", "我叫安娜", "你好安娜", "你好"]
    how = ["你好吗", "我很好", "你忙吗", "我不忙"]
    assert not starter.off_goal(p, {}, 0, names) and not starter.off_goal(p, {}, 1, how)
    assert starter.off_goal(p, {}, 0, how) == FIRST[0] and starter.off_goal(p, {}, 1, names) == FIRST[1]
    assert not starter.off_goal(p, {"茶": 1}, 1, names) and not starter.off_goal(p, {}, 1, [*names[:3], None])


def test_only_the_talk_that_missed_its_goal_is_written_again(tool):  # noqa: F811
    again = [["你好王芳", "Hello, Wang Fang."], ["你是李明吗", "Are you Li Ming?"], ["我是李明", "I am Li Ming."], ["你好李明", "Hello, Li Ming."]]
    data, sent, passed = run(tool, [whole(NAMES, again), {"plan": "x", "dialogs": HOW}, SAYS, FINE, ASK, OK], 1)
    assert passed and len(sent) == 6 and FIRST[1] in sent[1] and "REBUILD_CONTEXT" in sent[1]
    assert data["body"]["dialogs"][1][0] == "我叫安娜你呢" and data["body"]["dialogs"][5][0] == "我很好李明呢"


# The reviewer answers one question more in a request it gets anyway.
def review_state(**extra):
    s = {"body": {"scene": "How to Order Food", "dialogs": [["x", "y"]] * 8, "examples": [], "grammar": ""}, "owners": {}, "checked": {}}
    return s | extra, {"closed": True, "starter": {"done": ["Pets"]}}


def ask(s, plan, known=()):
    return script_review.single(s, plan, lambda x: "d", {"茶": 1} if known == () else known)


def test_the_reviewer_is_asked_whether_the_talks_fit():
    s, plan = review_state()
    text = ask(s, plan)
    assert '"fits":true' in text and "Title: How to Order Food" in text and s["fitting"]
    out = json.loads(script_review.expand('{"early":false,"scenes":[{"happens":"x","fits":true,"bad":[]},{"happens":"x","fits":false,"bad":[]}]}', s))
    assert out["verdict"] == "FAIL" and [x["index"] for x in out["issues"]] == [4, 5, 6, 7] and s["unfit"]
    text = ask(s, plan)
    assert '"fits"' not in text  # one such refusal in a lesson
    raw = '{"early":false,"scenes":[{"happens":"x","fits":false,"bad":[2]},{"happens":"x","bad":[]}]}'
    assert [x["index"] for x in json.loads(script_review.expand(raw, s))["issues"]] == [1]


def test_the_question_is_left_out_where_the_code_knows_better():
    s, plan = review_state()
    plan["starter"]["done"] = []  # the first lesson
    assert '"fits"' not in ask(s, plan, {})
    s, plan = review_state()
    assert '"fits"' not in ask(s, plan, None)  # a length edit of an approved lesson
    s, plan = review_state()
    ask(s, plan)
    assert json.loads(script_review.expand('{"early":false,"scenes":[{"happens":"x","bad":[]},{"happens":"x","bad":[]}]}', s))["verdict"] == "PASS"


def test_a_talk_that_does_not_fit_is_written_again_as_a_whole():
    s = {"split": True, "dialogue_ok": 0, "pending": {"dialogs": {"dialogs": [["x", "y"]] * 8}}, "row_authors": {"dialog2": ["m"] * 4}}
    dialogue_generation.reopen(s, [["dialogs", i, "P1", "task", "REVISE"] for i in range(4, 8)])
    c = s["candidates"]["dialog2"]
    assert c["rows"] == [None] * 4 and "goal" in c["errors"]["scene"]


# Found by feeding the ten measured drafts to the new code.
def test_talks_in_the_wrong_order_change_places(tool):  # noqa: F811
    data, sent, passed = run(tool, [whole(HOW, NAMES), SAYS, FINE, ASK, OK], 1)
    assert passed and len(sent) == 5 and data["body"]["dialogs"][0][0] == "你好你叫什么" and data["body"]["dialogs"][4][0] == "安娜你好吗"


def test_a_draft_that_misses_both_goals_hears_it(tool):  # noqa: F811
    talk = [["你好李明", "Hello, Li Ming."], ["你好安娜", "Hello, Anna."], ["你认识汤姆吗", "Do you know Tom?"], ["我认识汤姆", "I know Tom."]]
    other = [["安娜再见", "Goodbye, Anna."], ["李明再见", "Goodbye, Li Ming."], ["你认识王芳吗", "Do you know Wang Fang?"], ["我不认识", "I don't."]]
    data, sent, _ = run(tool, [whole(talk, other), {}], 1)
    assert data["drafts"] == 2 and "talk 1 misses goal 1, talk 2 misses goal 2" in sent[1]


@pytest.mark.parametrize("last,why", [("我很好你呢", "NO_ENDING"), ("你呢", "NO_REPLY"), ("安娜呢", "NO_REPLY")])
def test_an_answer_may_ask_back(last, why):
    talk = [["你好我叫安娜", "Hello, I'm Anna."], ["你好我叫汤姆", "Hello, I'm Tom."], ["你好吗", "How are you?"], [last, "And you?"]]
    out = story.scene(talk, 9)
    assert why in out.get("4", out.get("scene", ""))


def test_the_request_never_wants_what_the_check_refuses(tool):  # noqa: F811
    """你好吗 in the first talk took eight words. Then goal 2 asked for it and SAME_QUESTION refused it, 49 requests in a row."""
    first = [["你好吗", "How are you?"], ["我很好", "I'm fine."], ["你叫什么呢", "What's your name?"], ["我叫汤姆", "My name is Tom."]]
    bad = [["你好汤姆", "Hello, Tom."], ["你好安娜", "Hello, Anna."], ["你叫什么", "What's your name?"], ["我叫安娜", "I'm Anna."]]
    data, sent, passed = run(tool, [whole(first, bad), {"plan": "x", "dialogs": HOW}, SAYS, FINE, ASK, OK], 1)
    assert passed and len(sent) == 6 and data["body"]["dialogs"][4][0] == "安娜你好吗"
    assert "Ask nothing" not in sent[1]
    # Later lessons keep the rule, and there the request says so.
    s, plan, _ = talk_state("你 有 猫 吗 我 没有 狗 呢", ["你有猫吗", "我没有猫", "狗呢", "我有狗"])
    assert "do not ask for names or for anything told there" in dialogue_generation.prompt(s, plan, {"茶": 1})


def test_the_words_leave_room_for_both_goals(tool, eight):  # noqa: F811
    """Eight words of a good first talk without 吗, and nobody could ask 你好吗 any more."""
    first = [["你叫什么名字", "What's your name?"], ["我叫安娜", "My name is Anna."], ["认识你很高兴", "Nice to meet you."], ["我很高兴", "I'm glad."]]
    bad = [["安娜再见", "Goodbye, Anna."], ["李明再见", "Goodbye, Li Ming."], ["你叫什么", "What's your name?"], ["我叫李明", "I'm Li Ming."]]
    data, sent, _ = run(tool, [whole(first, bad), {}], 1)
    assert data["drafts"] == 2 and "no room is left for 好 吗" in sent[1]


def test_goal_words(eight):
    assert starter.goal_words(0, {"你", "我"}) == ["叫"] and not starter.goal_words(0, {"是"}) and not starter.goal_words(0, {"叫"})
    assert starter.goal_words(1, {"好"}) == ["吗"] and not starter.goal_words(1, {"好", "吗"}) and not starter.goal_words(1, {"怎么样"})
    lines = ["你叫什么名字", "我叫安娜", "认识你很高兴", "我很高兴", None, None, None, None]
    words, why = draft.survey(lines, {}, (), (True, False), True)
    assert "no room is left for" in why and "吗" in why  # 你 叫 什么 名字 我 认识 很 高兴 are eight
    lines[2:4] = "我叫汤姆", "你好汤姆"
    words, why = draft.survey(lines, {}, (), (True, False), True)
    assert why is None and {"好", "吗"} <= {z for z, _ in words}
    assert "吗" not in {z for z, _ in draft.survey(lines, {}, (), (True, False))[0]}  # later lessons know it


def test_words_chosen_first_carry_both_goals():
    plan = {"open": starter.words_open(()), "grammar": []}
    assert "吗" in starter.starved(plan, "你 我 叫 什么 名字 你好 呢 谢谢".split(), ())
    assert "叫" in starter.starved(plan, "你 我 好 吗 很 不 忙 你好".split(), ())
    assert not starter.starved(plan, "你 好 叫 什么 我 呢 吗 很".split(), ())
    rows = [[z, "x"] for z in "你 好 叫 什么 我 呢 很".split()]
    assert starter.complete(plan, rows, ())[-1][0] == "吗"


def write(second, known, first=NAMES):
    """One new second talk after a finished first one."""
    bare = [["".join(re.findall("[一-鿿]", z)), e] for z, e in first]
    s, plan, api = talk_state("你 好 叫 什么 我 呢 吗 很", ["x"])
    plan["goals"] = FIRST
    s["pending"]["dialogs"]["dialogs"] = [*bare, *[["", ""]] * 4]
    s["owners"], api.history, api.verified, api.measurements = {}, known, [], {}
    ok = dialogue_generation.accept({"plan": "x", "dialogs": second}, s, api, (), lambda *a: True, "m")
    return ok, s.get("candidates", {}).get("dialog2", {}).get("errors")


def test_a_rewritten_talk_is_held_to_its_goal():
    lost = [["你好安娜", "Hello, Anna."], ["你好李明", "Hello, Li Ming."], ["李明叫你吗", "Is Li Ming calling you?"], ["李明叫我", "Li Ming is calling me."]]
    ok, why = write(lost, {})
    assert not ok and why == {"scene": "FIRST_LESSON " + FIRST[1]}
    ok, why = write([["你叫什么呢", "What's your name?"], ["李明好", "Li Ming is fine."], ["你好吗", "How are you?"], ["我很好", "I'm fine."]], {"茶": 1})
    assert "FIRST_LESSON" not in str(why)
    ok, why = write([["安娜你好吗", "Anna, how are you?"], ["我很好", "I'm fine."], ["你叫什么", "What's your name?"], ["我叫安娜", "I'm Anna."]], {"茶": 1})
    assert not ok and {*why} == {"scene"} and "ASKED_BEFORE" in why["scene"]  # two bad lines, so a new talk


def test_a_talk_only_about_known_names_is_written_anew():
    again = [["你叫汤姆吗", "x"], ["是的我叫汤姆", "x"], ["你叫什么名字", "x"], ["我叫安娜", "x"]]
    assert "ASKED_BEFORE" in story.repeated([[r[0]] for r in NAMES], again)["scene"]


def test_a_new_start_forgets_the_goals():
    from acl_factory import section_repair

    s = {"body": {"scene": "x"}, "goals": GOALS, "fitting": True, "fix": {}, "owners": {}, "pending": {}, "done": [], "checkpoints": []}
    section_repair.restart(s, 1)
    assert "goals" not in s and "fitting" not in s


def talk_goals_plan():
    """A plan of a later beginner lesson."""
    from acl_factory import course_engine

    return course_engine.prepare([], {})[0] | {"policy": 152}
