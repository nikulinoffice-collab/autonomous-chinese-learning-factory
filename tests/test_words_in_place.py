"""Found on December 25 when all 1750 lessons were read again: rules nobody used in the talk, and 一个狗 for 一只狗."""

import re

from acl_factory import agents, written

LESSONS = written.lessons()
ANIMALS = "狗|猫|鸡(?!蛋|肉|汤)|鸭|鸟|兔子|虫子|蚂蚁|蝴蝶|老虎|猴子|羊|牛(?!奶|肉)|鱼(?!头)|熊猫|蛇|老鼠(?!标)|乌龟"
COUNTED = re.compile(f"[一两几三四五六七八九十百这那每]个(?:很?[大小新旧老黑白红长]的?|红色的|神秘的)?(?:{ANIMALS})")


def rows(lesson):
    return [z for talk in lesson["talks"] for z, _ in talk] + [z for z, _ in lesson["examples"] + written.extra(lesson)]


def test_the_word_of_the_rule_sounds_in_the_talks():
    """A pupil meets the word in the story first and only then hears the rule about it."""
    out = {}
    for n, lesson in LESSONS.items():
        talk = "".join(agents.join_clauses(z) for part in lesson["talks"] for z, _ in part)
        if any(part not in talk for part in re.findall("[\u4e00-\u9fff]+", lesson["point"])):
            out[n] = lesson["point"]
    assert out == {}


def test_animals_have_their_own_counting_word():
    assert COUNTED.search("汤姆家有三个猫") and COUNTED.search("一个很大的鱼") and not COUNTED.search("三个鸡蛋")
    assert [(n, z) for n, lesson in LESSONS.items() for z in rows(lesson) if COUNTED.search(z)] == []


def test_the_counting_word_for_animals_is_taught_before_it_is_used():
    # 只有, 只要 and 只是 are words of their own.
    first = min(n for n, lesson in LESSONS.items() for z in rows(lesson) if re.search("[一两几三四五六七八九十百这那每]只(?!有|要|是|能|好|想)", z))
    assert "只" in LESSONS[first]["words"]
