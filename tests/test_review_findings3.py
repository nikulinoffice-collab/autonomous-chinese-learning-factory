"""Findings of the third code review, December 23, version 17ef370."""

import json
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
from test_draft import ASK, whole
from test_review_findings2 import talk_state
from test_starter import FINE, OK, run, tool  # noqa: F401
from test_talk_goals import HOW, NAMES, SAYS, talk_goals_plan

from acl_factory import agents, dialogue_generation, directed, draft, lesson_v2, motion, punctuation, staged, starter, timing
from acl_factory.curriculum import Phrase


# 1. A word taught earlier is no doubt when the lesson is put together.
def test_a_taught_word_is_not_refused_at_the_end():
    known = {"你": 1, "我": 1, "有": 1, "吗": 1, "空调": 1, "没有": 1}
    body = {"scene": "Talking About Your Room", "words": [["桌子", "table"], ["椅子", "chair"], ["床", "bed"], ["灯", "lamp"], ["房间", "room"], ["新", "new"]],
            "dialogs": [["你有空调吗", "Do you have an air conditioner?"], ["我有空调", "I have an air conditioner."], ["你有桌子吗", "Do you have a table?"], ["我有新桌子", "I have a new table."],
                        ["你有椅子吗", "Do you have a chair?"], ["我有新椅子", "I have a new chair."], ["房间有床吗", "Is there a bed in the room?"], ["房间有新灯", "The room has a new lamp."]],
            "examples": [["我有新床", "I have a new bed."], ["你有新灯", "You have a new lamp."]], "grammar": "Put 有 between the person and the thing.", "homework": "Tell a friend what your room has"}
    plan = talk_goals_plan()
    valid, errors = staged.normalize(body, plan, (), known)
    assert not errors, errors
    unit = agents.parse(json.dumps(body), (), plan)
    assert unit.sentences[0].hanzi == "你有空调吗" and "kōng" in unit.sentences[0].pinyin
    # The writer still hears about a word that nobody has taught.
    assert "UNCLEAR" in str(staged.normalize(body, plan, (), {})[1])


# 2. Ten words, each in a sentence of its own.
def spread(tool):  # noqa: F811
    data = run(tool, [whole(NAMES, HOW), SAYS, FINE, ASK, OK], 1)[0]
    from acl_factory import course_engine

    plan, review = course_engine.prepare([], {})
    unit = agents.parse(json.dumps(data["body"]), review, plan | {"policy": 152})
    words = "今天 today|现在 now|明天 tomorrow|学校 school|学习 study|中文 the Chinese language|商店 store|工作 work|家 home|一点 a little"
    words = tuple(Phrase(z, agents.reading(z), g) for z, _, g in (x.partition(" ") for x in words.split("|")))
    said = tuple(Phrase(z, agents.reading(z), "I really have to go there early today.") for z in
                 ("我今天很忙", "你现在忙吗", "我明天去", "他在学校", "我学习汉语", "你说中文吗", "商店很大", "我去工作", "你回家吗", "我会一点"))
    return replace(unit, words=words, scenes=(said[:4], said[4:8]), examples=said[8:])


def tenths(line):
    """Length of a clip, measured on real recordings."""
    if line.phrase:
        length = (0.466 + 0.1528 * len(line.text)) / (0.82 if line.style == "slow" else 1)
    else:
        length = 0.363 + 0.0584 * len(line.text)
    return round(10 * length)


def blocks_of(unit, monkeypatch):
    from acl_factory import script_qa

    monkeypatch.setattr(script_qa, "audit", lambda *a, **k: None)  # only the length is looked at
    return lesson_v2.lesson_script(1, unit)


def test_a_slow_line_counts_as_slow():
    for text, style in (("我", "slow"), ("我今天很忙", "slow"), ("我今天很忙", "model")):
        line = SimpleNamespace(phrase=1, text=text, style=style)
        assert abs(directed.spoken(line) - tenths(line) / 10) <= 0.06


@pytest.mark.parametrize("slower", [1, 1.1, 1.2])
def test_ten_words_in_ten_sentences_fit_the_chapter(tool, monkeypatch, slower):  # noqa: F811
    unit = spread(tool)
    blocks = blocks_of(unit, monkeypatch)
    directed.estimate(blocks)
    if slower > 1:  # with every translation spoken it would not fit
        assert timing.ranges([(x, slower * tenths(x)) for x in blocks[3]], 3)[0] > timing.TARGET[3] + timing.MARGIN[3]
    events = timing.plan([[(x, round((slower if i == 3 else 1) * tenths(x))) for x in b] for i, b in enumerate(blocks)])
    chapter = [line for *_, i, line in events if i == 3]
    assert events[-1][2] == 6000
    # Every word is still explained and heard with its sentence.
    assert {w.gloss for w in unit.words} <= {x.text.rstrip(".").lower() if x.text != "The Chinese language." else "the Chinese language" for x in chapter if not x.phrase}
    assert len([x for x in chapter if x.style == "context"]) == 10


def test_the_estimate_is_close_to_real_speech(tool, monkeypatch):  # noqa: F811
    """It allowed 103 seconds for a chapter that took 136, and the lesson was thrown away after it was voiced."""
    for block in blocks_of(spread(tool), monkeypatch):
        block = [x for x in block if not x.optional]
        real = timing.ranges([(x, tenths(x)) for x in block], 3)[0] / 10
        assert abs(directed.least(block, 3) - real) < 0.02 * real


def test_a_chapter_that_cannot_fit_is_refused_before_it_is_voiced(tool, monkeypatch):  # noqa: F811
    blocks = blocks_of(spread(tool), monkeypatch)
    must = [x for x in blocks[3] if not x.optional]
    assert timing.ranges([(x, tenths(x)) for x in must], 3)[0] > 900
    blocks[3] = [*must, *must[1:20]]  # 135 seconds are allowed
    with pytest.raises(directed.TimingEstimate) as e:
        directed.estimate(blocks)
    assert e.value.section == 3
    with pytest.raises(timing.TimingError):
        timing.plan([[(x, tenths(x)) for x in b] for b in blocks])


# 3. A refused line leaves the words alone.
def second(rows, words="你 好 叫 什么 我 呢 很 高兴 认识 吗", first=("你好你叫什么", "我叫安娜你呢", "我叫汤姆", "你好汤姆"), own=()):
    s, plan, api = talk_state(words, first)
    s["body"]["words"] += [list(w) for w in own]
    s["talk_words"] += [z for z, _ in own]
    s |= {"owners": {}, "candidates": {}}
    api.verified, api.measurements, plan["starter"] = [], {}, {"done": [], "open": []}
    before = json.loads(json.dumps(s["body"]["words"]))
    ok = dialogue_generation.accept({"dialogs": rows}, s, api, (), lambda *a: True, "m")
    return s, before, ok


GOOD = [["你好吗", "How are you?"], ["我很好", "I'm fine."], ["认识你很高兴", "Nice to meet you."]]


@pytest.mark.parametrize("bad", [["我是老师", "I'm Tom, a teacher."], ["我是老师你好吗我很忙", "I'm a teacher."], ["我是长", "I am long."]])
def test_a_refused_line_changes_no_words(bad):
    s, before, ok = second([bad, *GOOD])
    assert not ok and "1" in s["candidates"]["dialog2"]["errors"] and s["body"]["words"] == before
    assert s["talk_words"] == [z for z, _ in before]


def test_an_accepted_line_still_brings_its_word():
    s, before, _ = second([["我不忙", "I'm not busy."], *GOOD[:2], ["", ""]])
    names = [z for z, _ in s["body"]["words"]]
    assert {"不", "忙"} <= {*names} and len(names) <= draft.MOST


def test_a_talk_that_is_dropped_gives_the_words_back():
    """熊猫 was the writer's own word. The code cannot bring it back later, it is not in the start list."""
    words, own = "你 好 叫 什么 我 呢 吗", [("熊猫", "panda"), ("雨伞", "umbrella"), ("沙发", "sofa")]
    same = [["你是老师吗", "Are you a teacher?"], ["我是老师", "I'm a teacher."], ["他是学生吗", "Is he a student?"], ["他是学生", "He is a student."]]
    s, before, ok = second(same, words, ("你叫什么", "我叫安娜", "你呢", "我叫汤姆"), own)
    assert not ok and s["candidates"]["dialog2"]["rows"] == [None] * 4, s["candidates"]
    assert s["body"]["words"] == before


# 4. Both talks refused.
def reviewed(category="task", lines=range(8)):
    s, plan, api = talk_state("你 好 吗 我 很 叫 什么", ["x"])
    s.pop("dialogue_ok")
    s["pending"], s["candidates"] = {}, {}
    s["body"]["dialogs"] = [*NAMES, *HOW]
    s["row_authors"] = {"dialog1": ["m"] * 4, "dialog2": ["m"] * 4}
    dialogue_generation.reopen(s, [["dialogs", i, "P1", category, "REVISE"] for i in lines])
    return s, plan


def test_the_writer_is_told_that_no_talk_fits_the_title():
    s, plan = reviewed()
    for key in ("dialog1", "dialog2"):
        assert "does not reach its goal" in s["candidates"][key]["errors"]["scene"]
    assert '"fix":{"scene":"REBUILD_CONTEXT write another talk, this one does not reach its goal"}' in dialogue_generation.prompt(s, plan, {})


def test_good_lines_stay_when_both_talks_have_a_bad_one():
    s, plan = reviewed("natural", (1, 6))
    assert [r is None for r in s["candidates"]["dialog1"]["rows"]] == [False, True, False, False]
    assert [r is None for r in s["candidates"]["dialog2"]["rows"]] == [False, False, True, False]
    assert "Replace ONLY turns [2]" in dialogue_generation.prompt(s, plan, {})


def test_two_bad_lines_in_two_talks_cost_two_short_requests(tool):  # noqa: F811
    bad = FINE | {"scenes": [{"happens": "x", "bad": [4]}, {"happens": "x", "bad": [4]}]}
    data, sent, passed = run(tool, [whole(NAMES, HOW), SAYS, bad, {"dialogs": [["你好汤姆", "Hello, Tom."]]}, {"dialogs": [["很好", "Very good."]]}, FINE, ASK, OK], 1)
    assert "Replace ONLY turns [4]" in sent[3] and "Replace ONLY turns [4]" in sent[4]
    assert passed and len(sent) == 8 and [z for z, _ in data["body"]["dialogs"]][3::4] == ["你好汤姆", "很好"]


# 5. Li Ming's.
def test_a_name_may_own_something():
    for text in ("Tell a friend about Li Ming's day", "Meeting Li Ming’s Friend", "Ask for Wang Fang's name", "Li Ming's and Wang Fang's names"):
        assert not agents.has_pinyin(text), text
    assert agents.scalar("homework", "Tell a friend about Li Ming's day", 9)
    for text in ("Use ni and hao", "Li is a name", "Say hen to Li Ming"):
        assert agents.has_pinyin(text), text
    assert not starter.misnamed("李明的朋友", "Li Ming's friend")


# 6. The lit character is the one that is heard. Real clips of Yunxi, the starts are taken from the voice model.
REAL = json.loads((Path(__file__).parent / "yunxi_syllables.json").read_text())


def misses(row, monkeypatch):
    z = punctuation.bare(row["text"])
    phrase = Phrase(z, row["pinyin"], row["english"], row["author"])
    assert punctuation.shown(phrase) == row["text"]
    monkeypatch.setitem(motion.art.SYL, z, row["pinyin"].split())
    pcm = np.repeat(np.array(row["loudness"], "<i2"), 240).tobytes()
    _, edges = motion.alignment(pcm, SimpleNamespace(phrase=phrase, text=z))
    assert edges[0] == 0 and edges[-1] == len(row["loudness"]) and edges == sorted(set(edges)) and len(edges) == len(z) + 1
    return [abs(10 * e - s) for e, s in zip(edges[1:-1], row["starts_ms"][1:], strict=True)]


def test_the_light_follows_the_real_voice(monkeypatch):
    """One frame of the video is 40 ms. The old way missed by 72 on average, with a comma by 77."""
    paused = [r for r in REAL if punctuation.PAUSED.fullmatch(r["text"].rstrip("，？！。"))]
    assert len(paused) == 18 and len(REAL) == 28
    for rows in (paused, REAL):
        all_ = [m for r in rows for m in misses(r, monkeypatch)]
        assert np.mean(all_) < 42 and np.percentile(all_, 90) < 100


def test_one_character_and_silence(monkeypatch):
    monkeypatch.setitem(motion.art.SYL, "我", ["wǒ"])
    line = SimpleNamespace(phrase=Phrase("我", "wǒ", "I"), text="我")
    for level in (0, 3000):
        assert motion.alignment(np.full(240 * 50, level, "<i2").tobytes(), line)[1] == [0, 50]


def test_the_writer_hears_that_the_lesson_is_too_long(tool, monkeypatch):  # noqa: F811
    real, calls = directed.estimate, []

    def estimate(blocks, layout=None):
        calls.append(1)
        if len(calls) == 1:
            raise directed.TimingEstimate(3, -40)
        return real(blocks, layout)

    monkeypatch.setattr(directed, "estimate", estimate)
    _, sent, _ = run(tool, [whole(NAMES, HOW), SAYS, {}], 1)
    assert "this lesson takes too long to say, use shorter lines" in sent[2]


OWN = ("你 好 叫 什么 我 呢 吗", ("你叫什么", "我叫安娜", "你呢", "我叫汤姆"), [("熊猫", "panda"), ("雨伞", "umbrella"), ("沙发", "sofa")])


@pytest.mark.parametrize("bad", [["我是老师他很忙", "I'm Tom."], ["你是老师", "I'm Tom, a teacher."], ["我长是", "I am long."], ["他看好", "He looks fine."]])
def test_the_next_line_still_finds_the_words(bad):
    """One refused line took 熊猫 away, then the good line with 熊猫 was refused as well."""
    words, first, own = OWN
    s, *_ = second([bad, ["你好熊猫", "Hello, panda."], ["我叫雨伞", "I'm called Umbrella."], ["沙发呢", "And the sofa?"]], words, first, own)
    assert {*s["candidates"]["dialog2"]["errors"]} == {"1"}, s["candidates"]


def again(s, rows):
    plan = {"limit": 8, "turn_max": 8, "closed": True, "goal": "g", "starter": {"done": [], "open": []}}
    api = SimpleNamespace(course_plan=plan, history={}, correction=None, verified=[], measurements={})
    return dialogue_generation.accept({"dialogs": rows}, s, api, (), lambda *a: True, "m")


def test_words_come_back_when_repairs_do_not_help():
    words, first, own = OWN
    s, before, _ = second([["安娜你好吗", "Anna, how are you?"], ["我是老师", "I'm a teacher."], ["", ""], ["你好安娜", "Hello, Anna."]], words, first, own)
    assert "老师" in s["talk_words"]
    for _ in range(dialogue_generation.REPAIRS + 1):
        again(s, [["", ""]])
    assert s["candidates"]["dialog2"]["rows"] == [None] * 4 and s["body"]["words"] == before


def test_a_line_that_goes_takes_only_its_own_words():
    words, first, own = OWN
    # The last line may not be a question. 他 goes with it, 忙 of the good line stays.
    s, before, _ = second([["安娜你好吗", "Anna, how are you?"], ["我忙", "I'm busy."], ["你忙吗", "Are you busy?"], ["他忙吗", "Is he busy?"]], words, first, own)
    names = [z for z, _ in s["body"]["words"]]
    assert s["candidates"]["dialog2"]["rows"][3] is None and "忙" in names and "他" not in names


def test_a_refusal_of_everything_says_why():
    s, plan = reviewed("natural", ())
    dialogue_generation.reopen(s, [["dialogs", None, "P1", "safety", "REVISE"]])
    assert all("refused this one: safety" in c["errors"]["scene"] for c in s["candidates"].values()) and len(s["candidates"]) == 2
