"""The learner hears and sees 你好，你好吗？ while phrases are still compared without marks."""

import sys
from importlib.util import find_spec
from types import SimpleNamespace

import pytest

from acl_factory import agents, punctuation, yunxi

# misaki has no release for Python 3.13. The tests in GitHub Actions run on 3.12, like the worker.
SPEECH = pytest.mark.skipif(sys.version_info >= (3, 13) and not find_spec("misaki"), reason="misaki needs Python 3.12")


class Vocab(dict):
    """Every sign is its own number, so a test can read the sounds back."""

    def __missing__(self, sign):
        return ord(sign)

    def get(self, sign, other=None):
        return self[sign]


VOCAB = Vocab()


@pytest.mark.parametrize("z,gloss,want", [
    ("你好你好吗", "Hello! How are you?", "你好，你好吗？"), ("不谢谢", "No, thank you.", "不，谢谢。"),
    ("我很好你呢", "I'm good, and you?", "我很好，你呢？"), ("安娜你好", "Anna, hello!", "安娜，你好！"),
    ("你好李明", "Hello, Li Ming!", "你好，李明！"), ("他是老师对吗", "He is a teacher, right?", "他是老师，对吗？"),
    ("对不起我不认识他", "Sorry, I don't know him.", "对不起，我不认识他。"),
    ("我想去但是我很忙", "I want to go, but I'm busy.", "我想去，但是我很忙。"),
    ("你喝茶吗", "Do you drink tea?", "你喝茶吗？"),
])
def test_marks_come_back(z, gloss, want):
    assert punctuation.marked(z, gloss) == want


@pytest.mark.parametrize("z,gloss", [("你好", "hello"), ("不", "not"), ("茶", "")])
def test_a_word_stays_bare(z, gloss):
    assert punctuation.marked(z, gloss) == z and punctuation.beside(z, gloss) == [""] * len(z)


@pytest.mark.parametrize("z,gloss,want", [
    ("他不是老师", "No, he is not a teacher.", "他不是老师。"), ("不好吃", "No, not tasty.", "不好吃。"),
    ("好吃吗", "Good, is it tasty?", "好吃吗？"), ("今天明天都忙", "Busy today, and tomorrow too.", "今天明天都忙。"),
    ("是不是你", "Yes, is it you?", "是不是你？"),
])
def test_no_comma_without_a_sure_match(z, gloss, want):
    assert punctuation.marked(z, gloss) == want


def test_marks_never_change_the_characters():
    for z, gloss in (("你好你好吗", "Hello! How are you?"), ("不谢谢", "No, thank you.")):
        assert "".join(part for part, _ in punctuation.clauses(punctuation.marked(z, gloss))) == z
        assert len(punctuation.beside(z, gloss)) == len(z)
    assert punctuation.beside("你好你好吗", "Hello! How are you?") == ["", "，", "", "", "？"]


def said(z, gloss):
    py = punctuation.voiced(z, gloss, agents.reading(z))
    return "".join(chr(i) for i in yunxi.tokens(py, VOCAB, z, punctuation.marked(z, gloss)))


@SPEECH
def test_voice_hears_a_question_and_a_pause():
    assert said("你喝茶吗", "Do you drink tea?")[-1] == "?" and said("我喝茶", "I drink tea.")[-1] == "."
    assert said("茶", "tea")[-1] == "."
    # Both 好 stay low: the pause ends the first clause.
    first, second = said("你好你好吗", "Hello! How are you?").rstrip("?").split(",")
    assert [c for c in first if c in "→↗↓↘"] == ["↗", "↓"] == [c for c in second if c in "→↗↓↘"]
    # 不 rises in 不谢 but not before a pause.
    assert "↘" in said("不谢谢", "No, thank you.").split(",")[0] and "↗" in said("不谢", "Not at all.")


@SPEECH
@pytest.mark.parametrize("z,sound", [("他", "→"), ("茶", "↗"), ("我", "↓"), ("去", "↘"), ("吗", "")])
def test_each_tone_has_its_own_sign(z, sound):
    marks = [c for c in said(z, "") if c in "→↗↓↘"]
    assert marks == ([sound] if sound else [])


@SPEECH
def test_a_damaged_text_still_speaks_the_characters():
    py = agents.reading("你好")
    assert yunxi.tokens(py, VOCAB, "你好", "别的") == yunxi.tokens(py, VOCAB, "你好", "你好")


def test_one_recording_per_phrase():
    line = lambda z, g: SimpleNamespace(text=z, phrase=SimpleNamespace(pinyin=agents.reading(z), gloss=g))
    out = yunxi.script([[line("谢谢", "Thank you."), line("谢谢", "thank you")], [line("你好吗", "How are you?")]])
    assert out == {"谢谢": ["xiè xie", "谢谢"], "你好吗": ["nǐ hǎo ma", "你好吗？"]}


def test_screen_and_voice_agree_on_the_negation():
    assert agents.reading("他不是") == "tā bú shì" and agents.reading("不好") == "bù hǎo"
    assert punctuation.voiced("不谢谢", "No, thank you.", agents.reading("不谢谢")) == "bù xiè xie"
    assert agents.reading("他是谁") == "tā shì shéi"
    assert agents.same_sounds("tā bù shì shuí", "他不是谁")


def test_a_comma_inside_a_turn_is_accepted():
    assert agents.join_clauses("你好，你好吗？") == "你好你好吗？"
    assert agents.join_clauses(None) is None


@pytest.mark.parametrize("z,gloss,want", [
    ("不是我的", "No, it's not mine.", "不是我的。"),
    ("不是这个", "No, not this one.", "不是这个。"),
    ("是我的", "Yes, it's mine.", "是我的。"),
    ("是我们老师", "Yes, he is our teacher.", "是我们老师。"),
    ("不是我说的", "No, I didn't say that.", "不是我说的。"),
    ("不很忙", "No, not very busy.", "不很忙。"),
    ("不都是学生", "No, not all are students.", "不都是学生。"),
    ("不那么忙", "No, not so busy.", "不那么忙。"),
    ("可以再来", "Yes, you can come again.", "可以再来。"),
    ("对我很好", "Yes, he is good to me.", "对我很好。"),
    ("没有我的", "No, mine is not here.", "没有我的。"),
    ("是你老师", "Yes, your teacher.", "是你老师。"),
    ("对李明很好", "Yes, he is nice to Li Ming.", "对李明很好。"),
])
def test_a_comma_never_turns_the_meaning_around(z, gloss, want):
    """不是，我的 would mean the opposite of 不是我的."""
    assert punctuation.marked(z, gloss) == want


@pytest.mark.parametrize("z,gloss,want", [
    ("是我是学生", "Yes, I am a student.", "是，我是学生。"),
    ("不是他是学生", "No, he is a student.", "不是，他是学生。"),
    ("不我不忙", "No, I'm not busy.", "不，我不忙。"),
    ("对他很高", "Yes, he is tall.", "对，他很高。"),
    ("好我们走吧", "OK, let's go.", "好，我们走吧。"),
    ("好的我去", "Sure, I'll go.", "好的，我去。"),
    ("是的她是老师", "Yes, she is a teacher.", "是的，她是老师。"),
    ("有我有茶", "Yes, I have tea.", "有，我有茶。"),
    ("对很好", "Yes, very good.", "对，很好。"),
    ("不谢谢", "No, thank you.", "不，谢谢。"),
    ("好谢谢你", "OK, thank you.", "好，谢谢你。"),
    ("可以我去买", "Sure, I'll buy it.", "可以，我去买。"),
    ("好没问题", "OK, no problem.", "好，没问题。"),
])
def test_a_short_answer_stands_alone(z, gloss, want):
    assert punctuation.marked(z, gloss) == want
