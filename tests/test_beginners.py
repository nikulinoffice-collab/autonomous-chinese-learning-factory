"""The owner after the third trial video, December 25: the Chinese is too fast for the first lessons, long lines are
to be heard fast and slow, and in "This word means you" the voice made no pause before "you"."""

import re
from dataclasses import replace

import numpy as np
import pytest

from acl_factory import art, directed, order, yunxi
from acl_factory.lesson_v2 import Line, lesson_script
from test_free_length import unit_of
from test_written_lessons import LESSONS


@pytest.fixture
def unit(monkeypatch):
    return unit_of(monkeypatch)


def phrases(blocks):
    return [x for b in blocks for x in b if x.phrase]


def test_beginners_hear_slower_chinese(unit):
    pace = []
    for level in range(1, 7):
        said = phrases(lesson_script(1, replace(unit, plan={**unit.plan, "level": level})))
        assert len({x.pace for x in said}) == 1
        pace.append(said[0].pace)
    assert pace == sorted(pace) and pace[0] == 0.8 and pace[-1] == 1
    # A released lesson is restored with the old speed.
    old = phrases(lesson_script(1, replace(unit, plan={k: v for k, v in unit.plan.items() if k != "method"})))
    assert {x.pace for x in old} == {0} and all(len(row) == 2 for row in yunxi.script([old]).values())


def test_every_line_to_repeat_is_heard_at_two_speeds(unit):
    for i in order.TALKS.repeat[:2]:
        said = [x for x in lesson_script(1, unit)[i] if x.phrase and x.echo]
        assert [x.style for x in said] == ["model", "slow"] * 4 and [x.text for x in said[::2]] == [x.text for x in said[1::2]]
        for one, two in zip(said[::2], said[1::2], strict=True):
            assert directed.spoken(two) > 1.4 * directed.spoken(one)


def test_the_translation_stands_apart_from_the_explanation(unit):
    """A real silence before the quoted word, whatever voice reads the line."""
    line = next(x for b in lesson_script(1, unit) for x in b if x.text == "This word means “you”.")
    assert line.card.hanzi == "你" and directed.aloud(line.text) == "This word means: you."
    t = np.arange(24000 * 1.2) / 24000
    voice = 9000 * np.sin(2 * np.pi * 180 * t) * (0.6 + 0.4 * np.sin(2 * np.pi * 4 * t))
    out = np.frombuffer(directed.breathe(voice.astype("<i2").tobytes(), line), "<i2")
    quiet = np.abs(out) < 1
    longest = max(len(x) for x in re.findall("1+", "".join("1" if q else "0" for q in quiet)))
    assert longest >= 0.38 * 24000 and len(out) <= len(voice) + 0.4 * 24000
    assert np.abs(out[-6000:]).max() > 1000 and np.abs(out[:6000]).max() > 1000


def test_the_screen_shows_the_word_while_it_is_explained(unit, monkeypatch):
    monkeypatch.setattr(art, "SYL", {p.hanzi: p.pinyin.split() for p in (*unit.approved, *order.cues(unit))})
    explained = [x for b in lesson_script(1, unit) for x in b if x.card]
    assert {p.hanzi for p in unit.new} <= {x.card.hanzi for x in explained}
    seen = []
    monkeypatch.setattr(art, "vocab", lambda d, p, *a: seen.append((p.hanzi, a[-1])))
    for name, value in (("LAYOUT", order.TALKS), ("PLAN", order.goals(unit)), ("KEYS", order.keys(unit)), ("CURRENT_TITLE", unit.scene)):
        monkeypatch.setattr(art, name, value)
    art.base.cache_clear()
    for x in explained:
        art.frame(1, 2, x, 0.5, False, 1, 1, -1, 0, False, None, 1, True)
    art.base.cache_clear()
    assert seen == [(x.card.hanzi, x.hint or x.text) for x in explained]


def test_the_screen_shows_the_tone_that_is_heard(unit):
    hello, tired = order.hello(), next(p for p in unit.scenes[1] if p.hanzi == "我也很累")
    assert art.heard(hello, hello.pinyin.split()) == [2, 3]
    assert art.heard(tired, tired.pinyin.split())[-1] == 4


def test_the_first_lesson_explains_tones_and_the_word_before_a_feeling(unit):
    first = lesson_script(1, unit)
    assert [x.text for x in first[0] if x.phrase][:4] == ["妈", "麻", "马", "骂"]
    words = [x.text for x in first[2] if x.phrase]
    assert words.index("你") < words.index("好") < words.index("叫")
    rule = [x.text for x in first[8]]
    assert rule[1] == "我很累你呢" and any("adjective" in x and "very" in x for x in rule)
    assert any("no form of 'to be'" in x for x in rule)
    assert [p.hanzi for p in unit.examples] == ["我很好", "王芳很累"]


def test_only_a_question_about_the_learner_is_put_to_him():
    asked = [z for x in LESSONS if "talks" in x for talk in x["talks"] for z, _ in talk if z.endswith("？")]
    own = [z for z in asked if order.OWN.search(re.sub("[，。？！、]", "", z)) and not order.OTHERS.search(z)]
    assert {"你好，你叫什么？", "我很累，你呢？", "你喜欢跑步吗？"} <= {*own}
    assert not {"坐新地铁怎么去你家？", "你喜欢新买的椅子吗？", "明天你有时间吗？", "王芳，你好吗？"} & {*own}


def test_explanations_vary_and_keep_function_words_in_context(unit):
    """The owner after the last script, December 25: one bare word is not an explanation, and 很 is not "very" here."""
    blocks = lesson_script(1, unit)
    explained = [x.text for i in order.TALKS.words for x in blocks[i] if x.card and x.card in unit.new]
    assert len(explained) == len(unit.new) and all(len(x.split()) >= 4 for x in explained)
    assert len({x.split("“")[0] for x in explained if "“" in x}) >= 3
    assert "Use this before an adjective to describe how you feel." in explained and not any(x.text == "Very." for b in blocks for x in b)
    assert [blocks[i][0].text for i in order.TALKS.words] == ["Words you will need. Listen and repeat each word."] * 2


def test_the_learner_repeats_each_of_the_four_tones(unit):
    first = lesson_script(1, unit)[0]
    assert "Almost every Chinese syllable has a tone. Another tone makes another word." in [x.text for x in first]
    assert [x.gap for x in first if x.text in ("妈", "麻", "马", "骂")] == [4] * 4


def test_the_talk_is_introduced_with_both_names_or_none(unit):
    assert order.names(unit) == "Wang Fang and Li Ming"
    alone = tuple(p for p in unit.scenes[0] if "李明" not in p.hanzi)
    assert order.names(replace(unit, scenes=(alone, unit.scenes[1][1:3]))) == ""


def test_first_lesson_introduces_pinyin_before_tones_and_light_before_dialogue(unit):
    blocks = lesson_script(1, unit)
    first = blocks[0]
    texts = [x.text for x in first]
    pinyin = next(i for i, t in enumerate(texts) if "Pinyin" in t)
    first_tone = next(i for i, x in enumerate(first) if x.phrase)
    assert pinyin < first_tone
    assert sum("neutral tone" in t for t in texts) == 1
    assert any("memorizing everything" in t for t in texts)
    assert not any("Pinyin" in x.text or "neutral tone" in x.text for b in lesson_script(2, unit) for x in b)


def test_particle_function_is_not_the_context_translation(unit):
    blocks = lesson_script(1, unit)
    small = {x.of.hanzi: x.phrase.gloss for i in order.TALKS.words for x in blocks[i] if x.style == "step"}
    assert small["吧"] == "Let's take a break"
    assert small["吗"] == "How are you"
    assert small["呢"] == "And you"
    grammar = next(x for x in blocks[8] if x.card and x.hint)
    assert grammar.card in unit.examples
    assert "degree adverb" in grammar.hint and "no form of 'to be'" in grammar.text
