"""December 25, the owner: the lesson may last a little more or less than ten minutes, talks must sound natural
and the learner needs time to read, to understand and to repeat. The word stays on the screen meanwhile."""

import json
from types import SimpleNamespace

import numpy as np
import pytest

from acl_factory import art, directed, memory, motion, order, script_qa, timing, written
from acl_factory.written import protected
from acl_factory.lesson_v2 import Line, lesson_script, meaning
from test_written_lessons import Job, LESSONS

READY = {x["number"]: x for x in LESSONS}


def unit_of(monkeypatch, n=1, history=()):
    monkeypatch.setattr(memory, "generate", lambda *a: pytest.fail("a model was asked"))
    monkeypatch.setattr(memory, "lesson_ledger", lambda: None)
    monkeypatch.setattr(art, "register", lambda unit: None)
    monkeypatch.setattr(written, "lessons", lambda: READY)  # conftest hides them from other tests
    monkeypatch.setattr(written, "protected", protected)
    monkeypatch.setattr(written, "seal", lambda x: x.get("read"))  # also the lessons that the owner has not read
    return memory.approved(Job(list(history)))[0]


@pytest.fixture
def unit(monkeypatch):
    return unit_of(monkeypatch)


def sections(blocks, slower=1):
    return [[(x, round(slower * directed.spoken(x) * 10)) for x in b] for b in blocks]


def test_a_lesson_lasts_as_long_as_its_speech_and_pauses(unit):
    blocks = lesson_script(1, unit)
    short, long = (timing.natural(sections(blocks, k), order.TALKS) for k in (1, 1.1))
    assert short[-1][2] != timing.TOTAL and long[-1][2] > short[-1][2] + 150
    # Slower speech never eats the time of the learner, and no line is dropped.
    pauses = lambda events: [e - t for _, t, e, _, x in events if x.style not in directed.SLOW]  # noqa: E731
    assert pauses(short) == pauses(long) and len(short) == sum(map(len, blocks))
    report = script_qa.evidence(1, short, unit)
    assert report["seconds"] == short[-1][2] / 10 == sum(report["timing"]["lengths"]) / 10


def test_a_longer_sentence_gets_more_time():
    def gap(text, pause_=4.5):
        p = SimpleNamespace(hanzi=text, pinyin="", gloss="")
        return timing.pause([(Line(text, "slow", pause_, p, echo=2), 20)], 0, False, False, True)

    assert gap("你好") < gap("你今天怎么样") < gap("我明天想去北京看朋友")
    question = lambda z: timing.pause([(Line("Say it.", "question", 4.5), 9), (Line(z, "model", 1.6, z), 9)], 0, False, False, False)  # noqa: E731
    assert 45 <= question("好") < question("我明天想去北京看朋友") <= timing.LONGEST


def test_only_a_mistake_in_the_text_is_refused(unit):
    blocks = lesson_script(1, unit)
    directed.estimate(blocks, order.TALKS)
    with pytest.raises(timing.TimingError, match="overflow"):
        timing.natural(sections(blocks, 4), order.TALKS)
    with pytest.raises(directed.TimingEstimate):
        directed.estimate([b * 2 for b in blocks], order.TALKS)
    with pytest.raises(timing.TimingError, match="underfill"):
        timing.natural(sections([b[:3] for b in blocks]), order.TALKS)


def test_released_lessons_keep_ten_minutes_and_their_words(markers):
    assert order.of(markers.plan) is None and order.of({"kind": "learn"}) is None
    lines = [x.text for b in lesson_script(2, markers) for x in b]
    assert "Listen for the key idea." in lines and not any(x.startswith("This word means") for x in lines)


def test_no_scraps_of_translation_are_read_aloud(unit):
    lines = [x.text for b in lesson_script(1, unit) for x in b if not x.phrase]
    assert "This word turns a sentence into a question." in lines and all(any(x.endswith(word) for x in lines) for word in ("“I”.", "“tired”."))
    for scrap in ("question ending", "suggestion ending", "and what about"):
        assert not any(scrap in x.lower() for x in lines), scrap


def test_every_grammar_word_of_the_course_is_said_in_full():
    glosses = {g for x in LESSONS for k in ("words", "new") for g in x.get(k, {}).values()}
    said = {g: meaning(SimpleNamespace(hanzi="字", gloss=g), True) for g in glosses}
    assert not [g for g, s in said.items() if (g.endswith(" ending") or "counting word" in g or "particle" in g) and not s.startswith("This word ")]
    assert said["counting word for books"] == "This word counts books." and said["look for"] == "This word means “look for”."
    assert said["be good at"] == "This word means “to be good at”." and said["tired"] == "This word means “tired”." and said["be called"] == "This word means “to be called”."


@pytest.fixture
def stage(unit, monkeypatch):
    """The frames of one line: what art.frame is asked to draw."""
    seen = []
    monkeypatch.setattr(art, "frame", lambda *a: seen.append(a) or art.Image.new("RGB", (8, 8)))
    monkeypatch.setattr(art, "poster", lambda *a, **k: art.Image.new("RGB", (1280, 720)))
    monkeypatch.setattr(art, "LAYOUT", order.TALKS)
    monkeypatch.setattr(motion, "alignment", lambda data, line: (np.ones(300), [0, 300]))
    monkeypatch.setattr(motion, "transition", lambda previous, current, *a: current)

    def play(tmp_path, lean=False):
        (tmp_path / "x").write_bytes(b"\1\0" * 2400)
        events = timing.natural(sections(lesson_script(1, unit)), order.TALKS)
        ticks = [k for k, _ in motion.shots(tmp_path, 1, events, lambda line: "x", True, lean)]
        assert ticks == sorted(set(ticks)) and ticks[-1] == events[-1][2] * motion.FPS // 10 - 1
        return events, seen

    return play


@pytest.mark.parametrize("lean", [False, True])
def test_a_word_is_shown_whole_then_drawn_slowly_then_rests(stage, tmp_path, lean):
    events, seen = stage(tmp_path, lean)
    pairs = [(a, b) for a, b in zip(events, events[1:]) if a[3] in order.TALKS.words and a[4].echo == 1]
    assert len(pairs) == 9  # the three light words are drawn in a short piece
    for first, second in pairs:
        whole = [f for f in seen if f[2] is first[4]]
        assert whole and all(f[10] is None for f in whole)  # no drawing at the first hearing
        drawn = [f[10] for f in seen if f[2] is second[4]]
        assert drawn == sorted(drawn) and drawn[0] < 0.1 and drawn[-1] == 1 and len(drawn) > 25
        length = second[2] - second[0]
        assert length - 10 >= timing.writing(second[4].text) >= 40  # four seconds or more, then one second of rest


def test_the_text_stays_while_it_is_repeated_and_hides_while_it_is_recalled(monkeypatch):
    shown = []
    monkeypatch.setattr(art, "vocab", lambda d, p, *a: shown.append(p))
    p = SimpleNamespace(hanzi="你好", pinyin="nǐ hǎo", gloss="hello")
    draw = lambda line, practice=True: art.frame(1, 4, line, 0.5, practice, 3, 0.6, -1, 0, False, None, 1, True)  # noqa: E731
    draw(Line("你好", "slow", 4.5, p, echo=2))
    assert shown == [p]
    draw(Line("你好", "model", 5, p, hidden=True))
    draw(Line("Say it in Mandarin. Hello", "question", 4.5))
    assert shown == [p]


def test_the_archive_accepts_the_new_length():
    source = (written.Path(timing.__file__).with_name("recovery.py")).read_text()
    assert '"seconds"] != 600' not in source and timing.LEAST <= timing.TOTAL <= timing.MOST
    assert json.dumps(timing.LEAST / 10) == "480.0"
