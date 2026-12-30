"""The owner after the trial video of December 25: he saw no structure and had a mess in his head.
One talk is finished before the other begins, the plan comes first and the key phrases last, in every lesson."""

import re
from dataclasses import replace

import pytest

from acl_factory import art, order, script_qa
from acl_factory.lesson_v2 import lesson_script
from test_free_length import unit_of
from test_written_lessons import LESSONS


@pytest.fixture
def unit(monkeypatch):
    return unit_of(monkeypatch)


def test_the_first_lesson_goes_step_by_step(unit):
    blocks = lesson_script(1, unit)
    one, two = ([p.hanzi for p in talk] for talk in unit.scenes)
    heard = [[x.text for x in b if x.phrase and x.echo != 1 and (i in order.TALKS.words or x.style != "step")] for i, b in enumerate(blocks)]
    assert heard[1] == one and heard[5] == two
    # Repetition contains the full ordered dialogue, then up to two contextual recall answers.
    for i, talk in ((3, one), (7, two)):
        assert heard[i][:len(talk)] == talk
        assert len(heard[i]) <= len(talk) + 2 and set(heard[i][len(talk):]) <= set(talk)
    # Role practice repeats all four lines and then replays the complete dialogue.
    for i, scene in ((4, unit.scenes[0]), (9, unit.scenes[1])):
        from acl_factory.punctuation import shown

        talk = [p.hanzi for p in scene]
        own = next((p.hanzi for p in scene if order.OWN.search(p.hanzi) and shown(p).endswith("？") and not order.OTHERS.search(p.hanzi)), None)
        assert heard[i] == [*talk, *talk, *([own] if own else [])]
    # The words of a talk come right after it, none of the other talk before its turn.
    assert {"叫", "什么", "我", "呢"} <= {*heard[2]} and not {"很", "也"} & {*heard[2]} and {"很", "也"} <= {*heard[6]}
    assert heard[0] == ["妈", "麻", "马", "骂", "你好", "你好"]  # the four tones and the first word of the course
    said = [x.text for x in blocks[0] if not x.phrase]
    assert "First, learn each other's names." in said and "Second, ask how someone is." in said
    assert heard[11] == [*one[:2], *two[:2]]
    assert order.TALKS.titles[4] == "Part 1: Speak" and len({*order.TALKS.titles}) == len({*order.STORY.titles}) == 12


def test_a_lesson_uses_only_three_commands(unit):
    blocks = lesson_script(1, unit)
    # The closing challenge is open-ended, not a translation prompt.
    assert any(x.style == "question" for x in blocks[-1])
    for block in blocks[:-1]:
        said = [x for x in block if not x.phrase]
        # The command comes once, before the first question of a step, then only what to say.
        commands, asked = [k for k, x in enumerate(said) if order.SAY in x.text], [k for k, x in enumerate(said) if x.style == "question"]
        assert len(commands) == bool(asked) and (not asked or commands[0] < asked[0])


def test_mixed_talks_are_refused(unit):
    blocks = lesson_script(1, unit)
    line = next(x for x in blocks[5] if x.phrase)
    for i, broken in (
        (2, [*blocks[2], replace(line, style="context")]),
        (1, blocks[5]),
        (11, [x for x in blocks[11] if x.style != "recap"]),
        (0, [x for x in blocks[0] if x.style != "plan"]),
    ):
        with pytest.raises(ValueError):
            script_qa.audit(1, [broken if k == i else b for k, b in enumerate(blocks)], unit)


def test_the_goals_of_every_lesson_can_be_read_aloud():
    from types import SimpleNamespace

    from acl_factory import course_map

    for n in LESSONS_NUMBERS:
        plan = {"method": 2, "goals": course_map.lesson(n - 1)["goals"]}
        for goal in order.goals(SimpleNamespace(plan=plan)):
            assert goal[0].isupper() and "the other " not in goal and not goal.endswith("the other"), (n, goal)
            assert re.fullmatch(r"[A-Za-z ,'’\-]{8,80}", goal), (n, goal)


LESSONS_NUMBERS = [x["number"] for x in LESSONS if "questions" not in x]


def test_the_screens_of_the_plan_and_of_the_key_phrases(unit, monkeypatch):
    monkeypatch.setattr(art, "SYL", {p.hanzi: p.pinyin.split() for p in (*unit.approved, *order.cues(unit))})
    for name, value in (("LAYOUT", order.TALKS), ("PLAN", order.goals(unit)), ("KEYS", order.keys(unit)), ("CURRENT_TITLE", unit.scene)):
        monkeypatch.setattr(art, name, value)
    art.base.cache_clear()
    blocks = lesson_script(1, unit)
    show = lambda i, line: art.frame(1, i, line, 0.5, False, 1, 1, -1, 0, False, None, 1, True).tobytes()  # noqa: E731
    plan = [show(0, x) for x in blocks[0] if x.style == "plan"]
    keys = [show(11, x) for x in blocks[11] if x.style == "recap" and x.phrase]
    assert len({*plan}) == 2 and len({*keys}) == 4  # the line that is read stands out
    art.base.cache_clear()


def test_two_people_have_two_voices(unit):
    """王芳 is a woman and 李明 a man, in every chapter where their lines are heard."""
    from acl_factory import yunxi

    said = {x.text: x.woman for b in lesson_script(1, unit) for x in b if x.phrase}
    assert [said[p.hanzi] for talk in unit.scenes for p in talk] == [False, True, False, True, False, True, False, True]
    rows = yunxi.script(lesson_script(1, unit))
    assert rows["我叫王芳你呢"][2:] == [True] and rows["我叫李明"][2:] == rows["也"][2:] == [False]
    from types import SimpleNamespace

    talk = [SimpleNamespace(hanzi=re.sub("[，？。！]", "", z), author=z, gloss="Yes.") for z in ("您好，请问您姓什么？", "这是我的姓名，李明。", "我叫王芳，是经理。", "很高兴认识您！")]
    assert [p.author for p in order.hers(talk)] == ["您好，请问您姓什么？", "我叫王芳，是经理。"]
