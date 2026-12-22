"""Light syllables on screen and in the voice, and a background that fits the topic."""

import inspect
from types import SimpleNamespace

import pytest

from acl_factory import agents, distribution, starter
from acl_factory.curriculum import Phrase
from acl_factory.tones import pronounced


@pytest.mark.parametrize("z,want", [
    ("谢谢", "xiè xie"), ("朋友", "péng you"), ("爸爸", "bà ba"), ("名字", "míng zi"), ("多少", "duō shao"),
    ("你朋友是学生吗", "nǐ péng you shì xué sheng ma"), ("我喜欢喝茶", "wǒ xǐ huan hē chá"),
    ("老师", "lǎo shī"), ("今天", "jīn tiān"), ("你好", "nǐ hǎo"), ("我说漂亮", "wǒ shuō piào liang"),
])
def test_light_syllables(z, want):
    assert agents.reading(z) == want


def test_voice_gets_the_light_tone():
    assert pronounced(agents.reading("谢谢")) == [4, 5]
    assert pronounced(agents.reading("朋友")) == [2, 5]


def test_word_and_sentence_agree():
    """A word is taught alone and then heard in a sentence, so both must read the same."""
    for z, _ in starter.POOL:
        if len(z) > 1:
            assert agents.reading(z) in agents.reading("我说" + z)


def test_released_lessons_stay_readable():
    assert agents.same_sounds("xiè xiè", "谢谢") and agents.same_sounds("xiè xie", "谢谢")
    assert not agents.same_sounds("xiē xie", "谢谢") and not agents.same_sounds("xiè", "谢谢")


def test_backups_of_released_lessons_can_be_restored():
    # The standard that lessons 1 and 2 were released with.
    assert "e4b15f2f226a57910f0414984c5eb0d739be555357fba94ee6bf1fb09214d4e6" in inspect.getsource(distribution.rebuild)


@pytest.fixture
def art(monkeypatch):
    pytest.importorskip("PIL")
    from acl_factory import art

    for name in ("CURRENT_TITLE", "CURRENT_THEME", "GREETING"):
        monkeypatch.setattr(art, name, getattr(art, name))
    yield art
    art.base.cache_clear()
    art.SYL.clear()


def lesson(scene, *glosses, plan=True):
    words = tuple(Phrase("茶", "chá", g) for g in glosses)
    return SimpleNamespace(scene=scene, words=words, approved=words, plan=None if plan is False else {"kind": "learn"})


@pytest.mark.parametrize("scene,glosses,place", [
    ("How to Greet People", ["hello", "tea"], "park"),
    ("Ordering Your First Coffee", ["want", "cup of"], "tea"),
    ("How to Ask the Price", ["money", "yuan"], "market"),
    ("Talking About Your Family", ["mom", "dad"], "home"),
    ("How to Say Your Job", ["teacher", "student"], "school"),
    ("Planning a Weekend Trip", ["train", "ticket"], "train"),
    ("Something Unusual Here", ["blue"], "park"),
])
def test_place_follows_the_topic(art, scene, glosses, place):
    assert art.theme_for(lesson(scene, *glosses)) == place


def test_every_place_is_drawn(art):
    assert set(art.PLACES) == {"tea", "market", "home", "school", "hotel", "train", "rain", "party", "city", "park"}
    art.scene.cache_clear()
    for place in art.PLACES:
        assert art.scene(place).size == (460, 540)


def test_register_switches_the_place(art, monkeypatch):
    monkeypatch.setitem(art.STROKES, "茶", [])
    art.register(lesson("How to Greet People", "hello"))
    assert art.theme_of(1) == art.theme_of(7) == "park" and art.GREETING
    art.register(lesson("How to Ask the Price", "money"))
    assert art.theme_of(1) == "market" and not art.GREETING
    art.register(lesson("Anything", "money", plan=False))
    assert art.theme_of(1) == art.THEMES[0]
