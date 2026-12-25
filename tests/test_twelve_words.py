"""The writer is asked for 6 to 8 new words, a lesson with 12 is not thrown away (owner's decision, December 23)."""

import json
from pathlib import Path

import pytest
from test_draft import ASK, whole
from test_starter import FINE, OK, run, tool  # noqa: F401
from test_talk_goals import SAYS

from acl_factory import agents, course_engine, directed, draft, lesson_v2, script_qa, section_repair, staged, starter, timing

TWELVE = ["你", "叫", "什么", "我", "呢", "很", "高兴", "认识", "好", "吗", "也", "再见"]
# Written by GPT-OSS 120B on December 23 (measured_two_talks.json), without 今天, 谢谢 and 好的.
MEET = [["你叫什么", "What is your name?"], ["我叫李明你呢", "I'm Li Ming, and you?"], ["我叫王芳", "I'm Wang Fang."], ["很高兴认识你", "Nice to meet you."]]
HOW = [["你好吗", "How are you?"], ["我很好你呢", "I'm good, and you?"], ["我也很好", "I'm good too."], ["再见", "See you later."]]


def lesson(tool):  # noqa: F811
    return run(tool, [whole(MEET, HOW), SAYS, FINE, ASK, OK], 1)


def test_a_draft_with_twelve_words_becomes_a_lesson(tool):  # noqa: F811
    data, sent, passed = lesson(tool)
    assert passed and len(sent) == 5, sent[1][:900]
    assert {z for z, _ in data["body"]["words"]} == {*TWELVE}
    assert "at most 7 different everyday words" in sent[0]  # still the aim


def test_its_video_has_room_for_every_word(tool):  # noqa: F811
    body = lesson(tool)[0]["body"]
    plan, review = course_engine.prepare([], {})
    plan["policy"] = 152
    unit = agents.parse(json.dumps(body), review, plan)
    blocks = lesson_v2.lesson_script(1, unit)  # runs script_qa.audit
    directed.estimate(blocks)
    assert script_qa.audit(1, blocks, unit)["echo_pairs"] == 22  # the release guard in the database wants 10 + words
    assert {x.text for x in blocks[3] if x.phrase and x.style != "context"} == {*TWELVE}


def test_every_word_is_explained_alone(tool):  # noqa: F811
    """The owner's condition for twelve: meaning, normal speed, slow speed and time to repeat, for each word."""
    from test_review_findings3 import tenths

    plan, review = course_engine.prepare([], {})
    unit = agents.parse(json.dumps(lesson(tool)[0]["body"]), review, plan | {"policy": 152})
    for slower in (1, 1.2):
        blocks = lesson_v2.lesson_script(1, unit)
        events = timing.plan([[(x, round(slower * tenths(x))) for x in b] for b in blocks])
        chapter = [(end - stop, line) for _, stop, end, i, line in events if i == 3]
        assert events[-1][2] == 6000 and len(unit.words) == 12
        for w in unit.words:
            at = [k for k, (_, x) in enumerate(chapter) if x.text == w.hanzi and x.style != "context"]
            assert [chapter[k][1].style for k in at] == ["model", "slow"] and at[1] == at[0] + 1
            assert chapter[at[0] - 1][1].text.rstrip(".").lower() == w.gloss.rstrip(".").lower()
            assert chapter[at[1]][0] >= 40  # four seconds to repeat
            assert len(w.pinyin.split()) == len(w.hanzi)  # a card for each character


def test_thirteen_words_are_too_many(tool):  # noqa: F811
    more = [["你今天好吗", "How are you today?"], *HOW[1:]]
    assert len({*TWELVE, "今天"}) == 13
    data, sent, _ = run(tool, [whole(MEET, more), {}], 1)
    kept = {z for z, _ in data["body"].get("words", [])}
    assert len(kept) <= 12
    assert len(draft.choose([{a + str(i) for a in "ab"} for i in range(7)])) == 6


def test_the_reason_asks_for_what_the_request_asks(eight):
    lines = ["我饿了", "你想吃什么", "喝茶多少钱", "吃饭吗", "那水吧", "他买书", "她看电影", "今天很热"]
    _, why = draft.survey(lines, {}, ())
    assert "too many" in why and "Keep 8 of them" in why and "Only" not in why


def test_the_other_path_keeps_twelve_words():
    p = {"focus": [], "preferred": 6}
    assert [section_repair.layout("words", p, n)[1] for n in (6, 8, 10, 12, 13)] == [6, 8, 10, 12, 6]
    rows = [[z, "word"] for z in TWELVE]
    assert starter.complete({"open": []}, rows, {}) == rows
    lacks = [[z, starter.GLOSS[z]] for z in ("你", "好", "叫", "什么", "呢", "很", "高兴", "认识")]
    assert "我" in [z for z, _ in starter.complete({"open": ["你", "我"], "done": []}, [*lacks, ["吗", "x"]], {})]


def week(count):
    fresh = [[str(i), "x", "X"] for i in range(count)]
    course = course_engine.target(0) | {"grammar": "X", "reviewed": True, "focus": []}
    return [{"record": {"course": course, "introduced": fresh, "review": [], "active": []}}]


def test_history_accepts_twelve_words_and_not_thirteen():
    for n in (6, 9, 12):
        assert course_engine.progression(week(n))["step"] == 1
    for n in (3, 13):
        with pytest.raises(ValueError, match="curriculum coverage"):
            course_engine.progression(week(n))


def test_no_place_keeps_the_old_limit():
    """One number in one place. The weekly lessons without new words still repeat 6 to 8 old ones."""
    root = Path(staged.__file__).parent
    for name in ("agents", "production_team", "recovery", "script_qa", "section_repair", "staged"):
        text = (root / f"{name}.py").read_text()
        assert "<= 8 or" not in text and "(6, 7, 8)" not in text and "6 <= len(words) <= 8" not in text, name
        assert "starter.WORDS" in text or "starter.MOST" in text or "import WORDS" in text or "starter.wanted" in text, name


# The hard cases once more, now with twelve places. The fixture `eight` keeps the old recordings.
FULL = ["你叫什么名字", "我叫安娜你呢", "认识你很高兴"]  # 你 叫 什么 名字 我 呢 认识 很 高兴: nine


def test_twelve_words_without_the_basic_ones_are_refused():
    _, why = draft.survey([*FULL, "我也很忙", *[None] * 4], {}, (), (True, False), True)  # eleven, 好 and 吗 are missing
    assert "no room is left for" in why and "吗" in why
    words, why = draft.survey([*FULL, "我也很忙", *[None] * 4], {}, (), (True, False), False)
    assert why is None and len(words) <= 12
    _, why = draft.survey(["你叫什么名字", "我叫安娜她呢", "认识你很高兴", "我也是老师", *[None] * 4], {}, (), (True, False), True)
    assert "you used 13 new words" in why and "Keep 8 of them" in why


def test_a_full_list_without_a_question_is_asked_again():
    plan = {"open": ["你", "我", "吗"], "done": []}
    rows = [[z, starter.GLOSS[z]] for z in ("你好", "你", "我", "他", "很", "好", "谢谢", "再见", "不客气", "老师", "她", "是")]
    assert starter.complete(plan, rows, {}) == rows and starter.starved(plan, [r[0] for r in rows], {})
    assert len(starter.complete(plan, rows[:11], {})) <= 12


def test_places_and_common_words_with_twelve():
    from test_review_findings2 import talk_state

    first = ["你好吗", "我很好", "你好吗", "我很好"]
    s, _, api = talk_state(" ".join(TWELVE), first)
    assert draft.free_places(s) == 7
    for i, z in enumerate(["叫", "名字", "也", "忙"]):
        draft.admit("我" + z, s, api)
        s["candidates"]["dialog2"]["rows"][i] = ["我" + z, "x"]
        assert not starter.unknown("我" + z, {z for z, _ in s["body"]["words"]}) and len(s["body"]["words"]) <= 12


def test_a_first_lesson_about_tea_is_still_refused(tool):  # noqa: F811
    tea = [["你喝茶吗", "Do you drink tea?"], ["我不喝茶", "I don't drink tea."], ["你要水吗", "Do you want water?"], ["我要水", "I want water."]]
    data, sent, passed = run(tool, [whole(MEET, tea), {"dialogs": HOW}, SAYS, FINE, ASK, OK], 1)
    assert "write another talk about something else, this is the first lesson" in sent[1] and passed and len(sent) == 6
    assert not any("茶" in z for z, _ in data["body"]["dialogs"])


@pytest.mark.parametrize("limit,lines", [(12, ["你好你叫什么名字", "我叫安娜你呢", "我叫汤姆", "我也很高兴认识你"]), (10, ["你好你叫什么", "我叫安娜你呢", "我叫汤姆", "很高兴认识你"]), (8, ["你好你叫什么", "我叫安娜你呢", "我叫汤姆", "认识你"])])
def test_hello_gives_its_place_to_a_basic_word(monkeypatch, limit, lines):
    """你好, 你 and 好 took three places, and the whole draft was refused for want of one."""
    monkeypatch.setattr(draft, "MOST", limit)
    words, why = draft.survey([*lines, *[None] * 4], {}, (), (True, False), True)
    names = {z for z, _ in words}
    assert why is None and {"你", "好", "吗"} <= names and "你好" not in names and len(names) == limit


def test_hello_stays_when_that_would_not_help():
    # 你 叫 什么 名字 我 呢 认识 很 高兴 也 忙 are eleven without 你好, 好 and 吗 are still missing.
    full = ["你好你叫什么名字", "我叫安娜你呢", "很高兴认识你", "我也很忙"]
    words, why = draft.survey([*full, *[None] * 4], {}, (), (True, False), True)
    assert "no room is left for" in why and len(words) <= 12
    # Nobody says 你 or 好 alone, so without 你好 the line could not be read.
    alone = ["安娜你好", "我叫什么名字呢", "我叫老师", "很高兴认识"]
    words, why = draft.survey([*alone, *[None] * 4], {}, (), (True, False))
    names = {z for z, _ in words}
    assert "你好" in names or {"你", "好"} <= names, (names, why)


def test_the_new_line_may_use_twelve_words():
    lines = ["你叫什么名字", "我叫安娜你呢", "我叫汤姆", "我也很好", "你叫李明吗", "我是李明", "你好吗", None]  # eleven
    words, why = draft.survey(lines, {"忙": "busy", "累": "tired"}, ())
    assert why is None and len(words) == 12 and "忙" in dict(words)


def test_the_last_review_has_room_for_twelve_words():
    """Long glosses, long lines and a full review: the request is split, never refused."""
    from types import SimpleNamespace

    from acl_factory import script_review
    from acl_factory.curriculum import Phrase

    rows = lambda n, z, g: [[z, g]] * n  # noqa: E731
    body = {"scene": "How to Talk About Your Daily Life", "words": rows(12, "公共汽车", "public bus in the city"), "dialogs": rows(8, "你今天坐公共汽车去吗", "Are you taking the city bus there today, Anna?"),
            "examples": rows(2, "我今天坐公共汽车去", "I am taking the city bus there today."), "grammar": "Put 坐 before the name of the thing that carries you to a place.", "homework": "Tell a friend how you go to work today"}
    phrases = lambda n, z, py: tuple(Phrase(z, py, "x") for _ in range(n))  # noqa: E731
    unit = SimpleNamespace(words=phrases(12, "公共汽车", "gōng gòng qì chē"), sentences=phrases(10, "你今天坐公共汽车去吗", "nǐ jīn tiān zuò gōng gòng qì chē qù ma"))
    state = {"body": body, "owners": {}}
    head = "x" * 420
    for done in ([], ["a"]):
        state.get("review165", {}).update(passed=done)
        assert len(script_review.prompt(state, head, unit, (), lambda x: "d").encode()) <= 3294
