"""The learner hears and sees 你好，你好吗？ while phrases are still compared without marks."""

import sys
from importlib.util import find_spec
from types import SimpleNamespace

import pytest

from acl_factory import agents, punctuation, script_review, yunxi
from acl_factory.curriculum import Phrase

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
    assert punctuation.marked(z, gloss) == z and punctuation.beside(Phrase(z, "", gloss)) == [""] * len(z)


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
        assert len(punctuation.beside(Phrase(z, "", gloss))) == len(z)
    assert punctuation.beside(Phrase("你好你好吗", "", "Hello! How are you?")) == ["", "，", "", "", "？"]


def said(z, gloss):
    py = punctuation.voiced(punctuation.marked(z, gloss), agents.reading(z))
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
    line = lambda z, g: SimpleNamespace(text=z, phrase=Phrase(z, agents.reading(z), g))
    out = yunxi.script([[line("谢谢", "Thank you."), line("谢谢", "thank you")], [line("你好吗", "How are you?")]])
    assert out == {"谢谢": ["xiè xie", "谢谢"], "你好吗": ["nǐ hǎo ma", "你好吗？"]}


def test_screen_and_voice_agree_on_the_negation():
    assert agents.reading("他不是") == "tā bú shì" and agents.reading("不好") == "bù hǎo"
    assert punctuation.voiced("不，谢谢。", agents.reading("不谢谢")) == "bù xiè xie"
    assert agents.reading("他是谁") == "tā shì shéi"
    assert agents.same_sounds("tā bù shì shuí", "他不是谁")


def test_a_comma_inside_a_turn_is_accepted():
    assert agents.join_clauses("你好，你好吗？") == "你好你好吗？"
    assert agents.join_clauses(None) is None


WRONG_BEFORE = """没有他高|No, he is taller.
没有我忙|No, I'm busier.
没有你好|No, you are better.
没有我不行|No, I have to be there.
对我来说很难|Yes, I find it hard.
对你有好处|Yes, you will feel better.
对我很好|Yes, I think she's nice to me.
对他很重要|Yes, he needs it.
不是他做的|No, he had nothing to do with it.
不是我说的|No, I heard it from Tom.
不是我的|No, it's not mine.
是我的|Yes, it's mine.
不都是学生|No, not all are students.
谢谢你们|Thanks, everyone!
谢谢你的茶|Thank you, the tea is great.
谢谢您老师|Thank you, teacher.
谢谢你来看我|Thanks, it's nice of you to visit.
谢谢大家|Thank you, everyone.
这是我朋友李明|This is my friend, Li Ming.
好吃饭吧|OK, let's eat.""".splitlines()


@pytest.mark.parametrize("row", WRONG_BEFORE)
def test_english_never_invents_a_pause(row):
    z, gloss = row.split("|")
    assert "，" not in punctuation.marked(z, gloss)


@pytest.mark.parametrize("raw,gloss,want", [
    ("好，吃饭吧！", "OK, let's eat.", "好，吃饭吧。"), ("我不是老师,我是学生", "I'm not a teacher, I'm a student.", "我不是老师，我是学生。"),
    ("真的吗？太好了！", "Really? That's great!", "真的吗？太好了！"), ("要热的、多少钱?", "Hot, please. How much?", "要热的，多少钱？"),
    ("有的， 要冰的吗", "Yes, do you want iced?", "有的，要冰的吗？"),
])
def test_the_writer_decides_where_to_pause(raw, gloss, want):
    state = {}
    punctuation.keep(state, {"dialogs": [[raw, gloss], None, ["茶", "Tea."]], "examples": None})
    z = punctuation.bare(raw)
    assert list(state["marks"]) == [z] and punctuation.marked(z, gloss, state["marks"][z]) == want


@pytest.mark.parametrize("raw", ["你喝茶吗？", "你好，吗", "他，的茶", "a，你好", "，你好", "一，二，三，四", None, 5])
def test_a_broken_pause_is_ignored(raw):
    assert punctuation.authored(raw) is None


def test_a_refused_pause_can_be_taken_back():
    """Otherwise the reviewer would refuse the same comma again and again."""
    state = {}
    punctuation.keep(state, {"dialogs": [["不，是我的", "It's not mine."], ["你好，李明", "Hello, Li Ming."]]})
    punctuation.keep(state, {"dialogs": [["不是我的。", "It's not mine."], [None, "x"], [], "x"]})
    assert state["marks"] == {"你好李明": "你好，李明"}


def test_marks_of_another_sentence_are_ignored():
    assert punctuation.marked("你好", "Hello.", "你好，李明") == "你好。"


def test_the_reviewer_sees_the_pauses():
    talk = [["好吃饭吧", "OK, let's eat."]] * 8
    state = {"body": {"dialogs": talk}, "owners": {}, "marks": {"好吃饭吧": "好，吃饭吧"}}
    assert "好，吃饭吧" in script_review.single(state, {"closed": True}, str)
    # Another pause is another text, so it is reviewed again.
    before = script_review.step_digest(state, "talk", str)
    assert before != script_review.step_digest({**state, "marks": {}}, "talk", str)
