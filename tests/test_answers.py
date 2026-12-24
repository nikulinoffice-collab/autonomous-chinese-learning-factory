"""What the trial of lesson 1 on December 24 let through. The lines are the ones the models wrote, no network."""

import pytest
from test_after_trial import state

from acl_factory import dialogue_generation, draft, story

PLAN = {"limit": 9, "turn_max": 9, "closed": True}


def rows(text):
    return [dialogue_generation.row_value(x.strip().split("="), PLAN) for x in text.split("/")]


def faults(text):
    return story.scene(rows(text), story.MIN_FIRST)


WEAK = "你叫什么？=Hello, name?/我叫王芳，你呢？=I name Wang Fang, you?/很高兴认识你。=Nice to meet you./很高兴见你。=Nice meet you."


def test_the_weak_talk_of_the_trial_is_refused():
    found = faults(WEAK)
    # The last line is right as soon as the third one tells the name.
    assert {*found} == {"3"} and found["3"].startswith("NO_ANSWER") and "我叫" in found["3"]
    assert faults(WEAK.replace("很高兴认识你。=Nice to meet you.", "我叫李明。=I'm Li Ming.")) == {}


@pytest.mark.parametrize("text,line", [
    ("你好，你叫什么？=Hi, what's your name?/很高兴认识你。=Nice to meet you./我叫王芳。=I'm Wang Fang./你好，王芳。=Hello, Wang Fang.", "2"),
    ("你好，我是安娜，你呢？=Hi, I'm Anna. And you?/你好，安娜。=Hello, Anna./你是学生吗？=Are you a student?/我是学生。=I'm a student.", "2"),
    ("你喝茶吗？=Do you drink tea?/我喝茶，你呢？=I do. And you?/谢谢。=Thank you./不客气。=You're welcome.", "3"),
    ("你好吗？=How are you?/我很好，你呢？=I'm good. And you?/再见，王芳。=Goodbye, Wang Fang./明天见。=See you tomorrow.", "3"),
    ("你是老师吗？=Are you a teacher?/很高兴认识你。=Nice to meet you./我是学生。=I'm a student./我也是学生。=I'm a student too.", "2"),
])
def test_a_question_waits_for_its_answer(text, line):
    assert faults(text)[line].startswith("NO_ANSWER")


@pytest.mark.parametrize("text", [
    "你是谁？=Who are you?/我是安娜的妈妈。=I'm Anna's mom./很高兴认识你。=Nice to meet you./我也很高兴。=Nice to meet you too.",
    "你是王芳吗？=Are you Wang Fang?/不是，我是安娜。=No, I'm Anna./你好，安娜。=Hello, Anna./很高兴认识你。=Nice to meet you.",
    "你叫什么？=What's your name?/对不起，你说什么？=Sorry, what did you say?/你叫什么名字？=What's your name again?/我叫安娜。=I'm Anna.",
    "我叫王芳，你呢？=I'm Wang Fang. And you?/我叫李明。=I'm Li Ming./很高兴认识你。=Nice to meet you./我也很高兴认识你。=Nice to meet you.",
    "你好，我是李明，你是学生吗？=Hi, I'm Li Ming. Are you a student?/是，你呢？=Yes. And you?/我也是。=Me too./太好了。=Great.",
])
def test_real_answers_pass(text):
    assert faults(text) == {}


def test_nice_to_meet_you_is_not_said_twice():
    found = faults("我叫王芳，你呢？=I'm Wang Fang. And you?/我叫李明。=I'm Li Ming./很高兴认识你。=Nice to meet you./很高兴见到你。=Good to meet you.")
    assert {*found} == {"4"} and found["4"].startswith("ECHO")


@pytest.mark.parametrize("z,said,right", [
    ("我叫王芳你呢", "I name Wang Fang, you?", "I'm Wang Fang, you?"),
    ("我叫李明", "I name is Li Ming.", "I'm Li Ming."),
    ("你好我是安娜", "Hello, I called Anna.", "Hello, I'm Anna."),
    ("我叫安娜", "My name Anna.", "I'm Anna."),
    ("我叫安娜", "Me Anna.", "I'm Anna."),
    ("我叫王芳你呢", "My name is Wang Fang, and you?", "My name is Wang Fang, and you?"),
    ("我叫李明", "I'm called Li Ming.", "I'm called Li Ming."),
    ("我叫李明", "Call me Li Ming.", "Call me Li Ming."),
    ("我是王芳", "It's me, Wang Fang.", "It's me, Wang Fang."),
])
def test_broken_english_before_a_name(z, said, right):
    assert story.polish(z, said) == right


def test_the_reason_keeps_the_answer():
    """我叫李明，见你 was sent back with 很高兴认识你 alone, so the next model dropped the name."""
    why = story.unsaid("我叫李明见你", "I'm Li Ming, nice to meet you.")
    assert why.startswith("NOT_CHINESE") and "我叫李明" in why


HOW = [["你好，你好吗？", "Hello! How are you?"], ["我很好。你呢？", "I am fine. You?"], ["我也很好。", "I am fine too."], ["再见。", "Good. See you."]]


def test_the_better_talk_fits_beside_a_first_talk_without_a_repeated_line():
    """It was one word too long only because the weak talk said both 认识 and 见."""
    def second(first, words):
        s, api = state(first, [z for z in words.split() if z != "见"])
        s["body"]["words"].append(["见", "see"])
        return dialogue_generation.accept({"dialogs": HOW, "words": [["好", "good"], ["也", "also"]]}, s, api, (), lambda *a: True, "m"), s

    ok, s = second([["你叫什么", "What's your name?"], ["我叫王芳你呢", "I'm Wang Fang, you?"], ["我叫李明", "I'm Li Ming."], ["很高兴见你", "Nice to meet you."]],
                   "吗 好 名字 你 我 是 叫 什么 呢 很 高兴 见")
    assert ok and "再见" in {z for z, _ in s["body"]["words"]} and len(s["body"]["words"]) <= draft.MOST


def opening(lines):
    """The first talk is written anew, the title and some words are there already."""
    s, api = state([], "你 我 叫 什么 好 吗".split())
    s.pop("dialogue_ok")
    s["pending"] = {}
    ok = dialogue_generation.accept({"dialogs": lines, "words": []}, s, api, (), lambda *a: True, "m")
    return ok, s


def test_a_first_talk_written_again_leaves_room_for_the_second():
    """The first answer was measured for that, a later one was not."""
    full = [["你好，你叫什么？", "Hi, what's your name?"], ["我叫王芳，你呢？", "I'm Wang Fang. And you?"], ["我叫李明，谢谢。", "I'm Li Ming, thanks."], ["再见，老师也忙。", "Goodbye, the teacher is busy too."]]
    ok, s = opening(full)
    assert not ok and "too many" in s["candidates"]["dialog1"]["errors"]["scene"]
    ok, _ = opening([["你叫什么？", "What's your name?"], ["我叫王芳，你呢？", "I'm Wang Fang. And you?"], ["我叫李明。", "I'm Li Ming."], ["很高兴认识你。", "Nice to meet you."]])
    assert ok
