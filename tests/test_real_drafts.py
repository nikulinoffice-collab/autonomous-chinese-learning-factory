"""The first drafts that free models really wrote on December 23. They took 10, 11 and 17 new words where 8 were asked for."""

import json
from pathlib import Path

import pytest
from test_draft import AGAIN, ASK, GRAMMAR, MEET, whole
from test_fruit_trial import RULE, TEA, WRONG
from test_starter import FINE, OK, run, tool  # noqa: F401

from acl_factory import dialogue_generation, draft, starter

pytestmark = pytest.mark.usefixtures("anygoal")

REAL = json.loads((Path(__file__).parent / "real_drafts.json").read_text())
SHOP = [["苹果多少钱", "How much are the apples?"], ["苹果两块钱", "The apples are two yuan."], ["你要多少", "How many do you want?"], ["我要两块钱", "Two yuan's worth, please."]]
WALK = [["你去哪儿", "Where are you going?"], ["我去李明家", "I'm going to Li Ming's home."], ["李明好吗", "Is Li Ming well?"], ["李明很好", "Li Ming is very well."]]


def test_a_draft_with_far_too_many_words_is_written_again(tool):  # noqa: F811
    """Its words were cut to 我 了 喝 吃饭 吗 那 水 吧. Nobody could talk with them, and ten requests were lost."""
    data, sent, passed = run(tool, [REAL["drinks"], whole(MEET, AGAIN), GRAMMAR, FINE, ASK, OK], 1)
    assert passed and len(sent) == 6 and data["drafts"] == 1
    assert "Step 3, words:" in sent[1] and "this is the first lesson, people say 你好 and get to know each other" in sent[1].split('"defects"')[1]


def test_the_writer_hears_how_many_words_there_were(tool, eight):  # noqa: F811
    _, sent, _ = run(tool, [REAL["drinks"], whole(MEET, AGAIN), GRAMMAR, FINE, ASK, OK], 1)
    assert "you used 18 new words: 你 想 吃 什么 我 喝 茶 多少 钱 吃饭 了 吗 那 水 吧 好 很 便宜. That is too many. Keep 8 of them" in sent[1]
    assert "too hard here: 饿, say it" in sent[1]  # HSK 3


def test_the_good_talk_stays_with_all_its_words(tool, anytopic, eight):  # noqa: F811
    """钱 was thrown out for 谢谢 of the bad second talk, and there was no 你 to speak to anybody."""
    data, sent, passed = run(tool, [REAL["fruit"], {"dialogs": SHOP}, RULE | {"examples": [["你要苹果", "You want apples."], ["我要两块苹果", "I want two yuan of apples."]], "broken": "要我两块苹果"}, FINE, WRONG, OK], 1)
    assert [z for z, _ in data["body"]["words"]] == ["你", "你好", "我", "要", "苹果", "多少", "钱", "两块"]
    assert passed and len(sent) == 6 and "谢谢" in sent[1].split('"fix"')[1]


def test_the_rest_of_a_draft_is_written_with_its_own_words(tool, anytopic, eight):  # noqa: F811
    _, sent, _ = run(tool, [REAL["hello"], {"dialogs": WALK}], 1)
    assert sent[1].split('"known":"')[1].split('"')[0].split() == ["你", "好", "吗", "我", "很", "再见"]
    assert "Use the words from known again and at most 2 new everyday words in each talk of HSK level 1 or easier. Step 3, words: every new word" in sent[1]


def test_after_three_drafts_with_too_many_words_the_words_come_first(tool):  # noqa: F811
    _, sent, _ = run(tool, [REAL["drinks"]] * draft.TRIES + [{}], 1)
    assert '"open"' in sent[3] and "Step 3, words:" not in sent[3]


def test_english_comes_first_then_chinese_then_the_words(tool):  # noqa: F811
    """One talk in a request, in the order that was measured."""
    _, sent, _ = run(tool, [whole(MEET, AGAIN), GRAMMAR, FINE, ASK, OK], 1)
    form = sent[0].split("Fill JSON only")[1]
    assert form.index('"english"') < form.index('"talk_a"') < form.index('"words"') and "ZH5" not in form


def test_words_that_can_ask_and_answer():
    assert draft.missing(["你好", "我", "要", "多少"], ()) == ["你"]
    assert draft.missing(["茶"], ()) == ["你", "我", "吗"] and draft.missing(["茶"], ("你", "我", "谁")) == []


def look(first, second, own=(), good=(True, True)):
    words, why = draft.survey([z or None for z in (first + "|" + second).split("|")], dict(own), (), good)
    return [z for z, _ in words], why


def test_no_room_for_the_basic_words_means_a_new_draft(eight):
    own = [("面包", "bread"), ("鸡蛋", "egg"), ("牛奶", "milk"), ("果汁", "juice")]
    words, why = look("请喝茶|请喝水|请喝牛奶|请喝果汁", "请吃面包|请吃鸡蛋|他很忙|他很累", own)
    assert "no room is left for 吗" in why
    # One line to patch is no new talk, so nothing is asked for.
    assert look("你好吗|我很好|你忙吗|我不忙", "你累吗|我很累|他好吗|")[1] is None


def test_the_broken_talk_gives_way():
    a, b = "你好吗|我很好|你忙吗|我不忙", "他是谁|他是老师|她是谁|她是学生"
    assert set("你好吗我很忙不") <= set(look(a, b, good=(True, False))[0])
    assert {"他", "是", "谁", "老师", "她", "学生"} <= set(look(a, b, good=(False, True))[0])


def test_a_talk_without_an_answer_does_not_take_the_words(tool):  # noqa: F811
    facts = [["他是老师", "He is a teacher."], ["她是学生", "She is a student."], ["他很忙", "He is busy."], ["她很累", "She is tired."]]
    data, sent, passed = run(tool, [whole(MEET, facts), {"dialogs": AGAIN}, GRAMMAR, FINE, ASK, OK], 1)
    assert passed and len(sent) == 6 and data["body"]["dialogs"][2][0] == "你叫什么名字"


@pytest.mark.parametrize("scene,ideas,plan,out", [
    ("A and B meet. A wants a drink.", "How to order drinks", "x", "How to Order Drinks"),
    ("Shop", "How to Say Goodbye, How to Buy Fruit", "Anna wants to buy fruit.", "How to Buy Fruit"),
    ("Shop", ["How to Buy Fruit", 3], "They buy fruit.", "How to Buy Fruit"),
    ("Shop", "How to Say Goodbye", "They buy fruit.", "Shop"),  # another topic is no title for this talk
    ("How to Buy Tea", "How to Buy Fruit", "They buy fruit.", "How to Buy Tea"),
    ("Shop", "Buy fruit, How to Buy Fruit", "They buy fruit.", "How to Buy Fruit"),
    ("Shop", "How to Eat Fruit, How to Buy Fruit Juice", "They buy fruit juice.", "How to Buy Fruit Juice"),
    ("Shop", None, None, "Shop"), (None, "How to Buy Fruit", "fruit", "How to Buy Fruit")])
def test_a_title_may_come_from_the_ideas(scene, ideas, plan, out):
    assert draft.title({"scene": scene, "ideas": ideas, "plan": plan}, lambda t: bool(t) and bool(starter.TITLE.match(t))) == out


def test_a_title_from_the_ideas_saves_the_request(tool):  # noqa: F811
    first = whole(MEET, AGAIN, scene="Two people meet and one of them asks for the name") | {"ideas": "How to Buy Tea, How to Ask a Name"}
    data, sent, passed = run(tool, [first, GRAMMAR, FINE, ASK, OK], 1)
    assert passed and len(sent) == 5 and data["body"]["scene"] == "How to Ask a Name"


def test_a_repeated_line_is_named_and_then_the_talk_is_dropped(tool):  # noqa: F811
    """The model sent 我喝水吧 three times, because it only read DUPLICATE_LOCAL."""
    second = [["你好", "Hello."], *AGAIN[1:]]
    same = ["我叫汤姆", "My name is Tom."]
    hole = [["", ""], *second[1:]]
    _, sent, passed = run(tool, [whole(MEET, hole), {"dialogs": [same]}, {"dialogs": [same]}, {"dialogs": AGAIN}, GRAMMAR, FINE, ASK, OK], 1)
    assert "我叫汤姆 is already in this talk, write a different line" in sent[2] and "Replace ONLY turns [1]" in sent[2]
    assert "REBUILD_CONTEXT" in sent[3] and '"ZH4"' in sent[3] and passed  # the whole talk at once


def test_a_line_of_the_other_talk_is_named(tool):  # noqa: F811
    _, sent, _ = run(tool, [whole(MEET, [["", ""], *AGAIN[1:]]), {"dialogs": [["你好吗", "How are you?"]]}, {}], 1)
    assert "你好吗 was said in the other talk, write a different line" in sent[2]


def test_free_places_need_open_words():
    s = {"body": {"words": [["你", "you"], ["好", "good"]], "examples": []}, "talk_words": ["你", "好"], "pending": {}}
    assert draft.free_places(s) == 0  # the grammar is built on these words
    del s["body"]["examples"]
    assert draft.free_places(s) == draft.MOST
    s["candidates"] = {"dialog1": dialogue_generation.empty() | {"rows": [["你好", "Hi."], None, None, None]}}
    assert draft.free_places(s) == draft.MOST - 2
