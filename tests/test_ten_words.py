"""The writer is asked for 6 to 8 new words, a talk with 10 is not thrown away (owner's decision, December 23)."""

import json
from pathlib import Path

import pytest
from test_draft import ASK, whole
from test_starter import FINE, OK, run, tool  # noqa: F401
from test_talk_goals import SAYS

from acl_factory import agents, course_engine, directed, draft, lesson_v2, script_qa, section_repair, staged, starter

TEN = ["你", "好", "叫", "什么", "我", "呢", "很", "高兴", "认识", "吗"]
MEET = [["你好你叫什么", "Hello, what's your name?"], ["我叫安娜你呢", "I'm Anna, and you?"], ["我叫汤姆", "I'm Tom."], ["很高兴认识你", "Nice to meet you."]]
HOW = [["安娜你好吗", "Anna, how are you?"], ["我很好你呢", "I'm fine, and you?"], ["我很高兴", "I'm very happy."], ["好", "Good."]]


def lesson(tool):  # noqa: F811
    return run(tool, [whole(MEET, HOW), SAYS, FINE, ASK, OK], 1)


def test_a_draft_with_ten_words_becomes_a_lesson(tool):  # noqa: F811
    data, sent, passed = lesson(tool)
    assert passed and len(sent) == 5, sent[1][:900]
    assert {z for z, _ in data["body"]["words"]} == {*TEN}
    assert "6 to 8 new words" in sent[0]  # still the aim


def test_its_video_has_room_for_every_word(tool):  # noqa: F811
    body = lesson(tool)[0]["body"]
    plan, review = course_engine.prepare([], {})
    plan["policy"] = 152
    unit = agents.parse(json.dumps(body), review, plan)
    blocks = lesson_v2.lesson_script(1, unit)  # runs script_qa.audit
    directed.estimate(blocks)
    assert script_qa.audit(1, blocks, unit)["echo_pairs"] == 20  # the release guard in the database wants 10 + words
    assert {x.text for x in blocks[3] if x.phrase and x.style != "context"} == {*TEN}


def test_eleven_words_are_still_too_many(tool):  # noqa: F811
    more = [["你好你叫什么名字", "Hello, what's your name?"], *MEET[1:]]
    data, sent, _ = run(tool, [whole(more, HOW), {}], 1)
    kept = {z for z, _ in data["body"].get("words", [])}
    assert len(kept) <= 10
    assert len(draft.choose([{"a", "b"}, {"c", "d"}, {"e", "f"}, {"g", "h"}, {"i", "j"}, {"k", "l"}])) == 5


def test_the_reason_asks_for_what_the_request_asks():
    lines = ["我饿了", "你想吃什么", "喝茶多少钱", "吃饭吗", "那水吧", "他买书", "她看电影", "今天很热"]
    _, why = draft.survey(lines, {}, ())
    assert "too many" in why and "Keep 8 of them" in why and "Only" not in why


def test_the_other_path_keeps_ten_words():
    p = {"focus": [], "preferred": 6}
    assert [section_repair.layout("words", p, n)[1] for n in (6, 8, 9, 10, 11)] == [6, 8, 9, 10, 6]
    rows = [[z, "word"] for z in TEN]
    assert starter.complete({"open": []}, rows, {}) == rows
    lacks = [[z, starter.GLOSS[z]] for z in ("你", "好", "叫", "什么", "呢", "很", "高兴", "认识")]
    assert "我" in [z for z, _ in starter.complete({"open": ["你", "我"], "done": []}, [*lacks, ["吗", "x"]], {})]


def week(count):
    fresh = [[str(i), "x", "X"] for i in range(count)]
    course = course_engine.target(0) | {"grammar": "X", "reviewed": True, "focus": []}
    return [{"record": {"course": course, "introduced": fresh, "review": [], "active": []}}]


def test_history_accepts_ten_words_and_not_eleven():
    for n in (6, 9, 10):
        assert course_engine.progression(week(n))["step"] == 1
    for n in (5, 11):
        with pytest.raises(ValueError, match="curriculum coverage"):
            course_engine.progression(week(n))


def test_no_place_keeps_the_old_limit():
    """One number in one place. The weekly lessons without new words still repeat 6 to 8 old ones."""
    root = Path(staged.__file__).parent
    for name in ("agents", "production_team", "recovery", "script_qa", "section_repair", "staged"):
        text = (root / f"{name}.py").read_text()
        assert "<= 8 or" not in text and "(6, 7, 8)" not in text and "6 <= len(words) <= 8" not in text, name
        assert "starter.WORDS" in text or "starter.MOST" in text or "import WORDS" in text, name


# The hard cases once more, now with ten places. The fixture `eight` keeps the old recordings.
FULL = ["你叫什么名字", "我叫安娜你呢", "认识你很高兴", "我是老师"]  # 你 叫 什么 名字 我 呢 认识 很 高兴 是 老师: eleven


def test_ten_words_without_the_basic_ones_are_refused():
    lines = [*FULL[:3], "我也很高兴", None, None, None, None]  # 你 叫 什么 名字 我 呢 认识 很 高兴 也
    _, why = draft.survey(lines, {}, (), (True, False), True)
    assert "no room is left for" in why and "吗" in why
    words, why = draft.survey([*FULL[:3], "我很高兴", *[None] * 4], {}, (), (True, False), False)
    assert why is None and len(words) <= 10


def test_a_full_list_of_ten_without_a_question_is_asked_again():
    plan = {"open": ["你", "我", "吗"], "done": []}
    rows = [[z, starter.GLOSS[z]] for z in ("你好", "你", "我", "他", "很", "好", "谢谢", "再见", "不客气", "老师")]
    assert starter.complete(plan, rows, {}) == rows and starter.starved(plan, [r[0] for r in rows], {})
    assert len(starter.complete(plan, rows[:9], {})) <= 10


def test_places_and_common_words_with_ten():
    from test_review_findings2 import talk_state

    first = ["你好吗", "我很好", "你好吗", "我很好"]
    s, _, api = talk_state(" ".join(TEN), first)
    assert draft.free_places(s) == 5
    for i, z in enumerate(["叫", "名字", "也", "忙"]):
        draft.admit("我" + z, s, api)
        s["candidates"]["dialog2"]["rows"][i] = ["我" + z, "x"]
        assert not starter.unknown("我" + z, {z for z, _ in s["body"]["words"]}) and len(s["body"]["words"]) <= 10


def test_a_first_lesson_about_tea_is_still_refused(tool):  # noqa: F811
    tea = [["你喝茶吗", "Do you drink tea?"], ["我不喝茶", "I don't drink tea."], ["你要水吗", "Do you want water?"], ["我要水", "I want water."]]
    data, sent, passed = run(tool, [whole(MEET, tea), {"dialogs": HOW}, SAYS, FINE, ASK, OK], 1)
    assert "write another talk about something else, this is the first lesson" in sent[1] and passed and len(sent) == 6
    assert not any("茶" in z for z, _ in data["body"]["dialogs"])


@pytest.mark.parametrize("limit,lines", [(10, ["你好你叫什么", "我叫安娜你呢", "我叫汤姆", "很高兴认识你"]), (8, ["你好你叫什么", "我叫安娜你呢", "我叫汤姆", "认识你"])])
def test_hello_gives_its_place_to_a_basic_word(monkeypatch, limit, lines):
    """你好, 你 and 好 took three places, and the whole draft was refused for want of one."""
    monkeypatch.setattr(draft, "MOST", limit)
    words, why = draft.survey([*lines, *[None] * 4], {}, (), (True, False), True)
    names = {z for z, _ in words}
    assert why is None and {"你", "好", "吗"} <= names and "你好" not in names and len(names) == limit


def test_hello_stays_when_that_would_not_help():
    # 你 叫 什么 名字 我 认识 很 高兴 and 你好 are nine, 好 and 吗 are still missing after 再见.
    full = ["你好你叫什么名字", "我叫安娜", "很高兴认识你", "再见"]
    words, why = draft.survey([*full, *[None] * 4], {}, (), (True, False), True)
    assert "no room is left for" in why and len(words) <= 10
    # Nobody says 你 or 好 alone, so without 你好 the line could not be read.
    alone = ["安娜你好", "我叫什么名字呢", "我叫老师", "很高兴认识"]
    words, why = draft.survey([*alone, *[None] * 4], {}, (), (True, False))
    names = {z for z, _ in words}
    assert "你好" in names or {"你", "好"} <= names, (names, why)


def test_the_new_line_may_use_ten_words():
    lines = ["你叫什么名字", "我叫安娜你呢", "我叫汤姆", "很好", "你叫李明吗", "我叫李明", "你好吗", None]  # nine with 吗 and 好
    listed = {"忙": "busy", "累": "tired"}
    words, why = draft.survey(lines, listed, ())
    assert why is None and len(words) == 10 and "忙" in dict(words)


def test_the_last_review_has_room_for_ten_words():
    """Long glosses, long lines and a full review: the request is split, never refused."""
    from types import SimpleNamespace

    from acl_factory import script_review
    from acl_factory.curriculum import Phrase

    rows = lambda n, z, g: [[z, g]] * n  # noqa: E731
    body = {"scene": "How to Talk About Your Daily Life", "words": rows(10, "公共汽车", "public bus in the city"), "dialogs": rows(8, "你今天坐公共汽车去吗", "Are you taking the city bus there today, Anna?"),
            "examples": rows(2, "我今天坐公共汽车去", "I am taking the city bus there today."), "grammar": "Put 坐 before the name of the thing that carries you to a place.", "homework": "Tell a friend how you go to work today"}
    phrases = lambda n, z, py: tuple(Phrase(z, py, "x") for _ in range(n))  # noqa: E731
    unit = SimpleNamespace(words=phrases(10, "公共汽车", "gōng gòng qì chē"), sentences=phrases(10, "你今天坐公共汽车去吗", "nǐ jīn tiān zuò gōng gòng qì chē qù ma"))
    state = {"body": body, "owners": {}}
    head = "x" * 420
    for done in ([], ["a"]):
        state.get("review165", {}).update(passed=done)
        assert len(script_review.prompt(state, head, unit, (), lambda x: "d").encode()) <= 3294
