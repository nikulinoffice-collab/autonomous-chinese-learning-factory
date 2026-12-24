"""Conversation rules. The rejected rows come from the first two generated lessons."""

from copy import deepcopy
from types import SimpleNamespace

import pytest

from acl_factory import course_engine, dialogue_generation, script_state, section_repair
from acl_factory import story

pytestmark = pytest.mark.usefixtures("ordinary")

LESSON1 = [["你要咖啡吗", "Do you want coffee"], ["加牛奶", "Add milk"],
           ["多糖", "More sugar"], ["好喝吗", "Is it good"]]
LESSON1B = [["拿杯子", "Take cup"], ["倒咖啡", "Pour coffee"], ["加糖", "Add sugar"], ["好喝", "Tastes good"]]
LESSON2 = [["茶叶在哪", "Where are the tea leaves"], ["拿热水", "Get some hot water"],
           ["倒茶壶", "Pour into the teapot"], ["闻香气", "Smell the tea aroma"]]
LESSON2B = [["放茶叶", "Put leaves"], ["烧热水", "Boil water"], ["用茶杯", "Use cup"], ["开始浸泡", "Start steep"]]
GOOD = [["你要喝咖啡吗", "Do you want some coffee?"], ["好的谢谢你", "Yes, thank you."],
        ["要加牛奶吗", "Would you like milk?"], ["加一点就好", "Just a little."]]


def polished(rows):
    return [[z, story.polish(z, e)] for z, e in rows]


@pytest.mark.parametrize("rows", [LESSON1, LESSON1B, LESSON2, LESSON2B])
def test_released_scenes_are_rejected(rows):
    assert "scene" in story.scene(polished(rows))


@pytest.mark.parametrize("rows", [
    GOOD,
    [["这个多少钱", "How much is this?"], ["二十块", "Twenty yuan."],
     ["太贵了", "That's too expensive."], ["那给你十八块", "Then eighteen for you."]],
    [["你吃早饭了没有", "Have you had breakfast yet?"], ["还没呢", "Not yet."],
     ["那我们一起去吃吧", "Then let's go eat together."], ["好啊走吧", "Sure, let's go."]],
])
def test_natural_scenes_pass(rows):
    assert story.scene(polished(rows)) == {}


def test_example_would_pass_but_cannot_be_copied(monkeypatch):
    rows = [list(r) for r in story.EXAMPLE]
    assert story.scene(rows) == {"scene": "COPIED_SAMPLE"}
    monkeypatch.setattr(story, "EXAMPLE", ())
    assert story.scene(rows) == {}


def test_row_defects():
    rows = deepcopy(GOOD)
    rows[3] = ["你要糖吗", "Do you want sugar?"]
    assert set(story.scene(rows)) == {"4"}
    rows = deepcopy(GOOD)
    rows[0] = ["我的茶杯在哪", "Where is teacup?"]
    assert set(story.scene(rows)) == {"1"}
    rows[0][1] = "Where is my teacup?"
    assert story.scene(rows) == {}
    rows[1], rows[3] = ["拿杯子", "Take the cup."], ["倒咖啡喝咖啡", "Pour coffee."]
    assert set(story.scene(rows)) == {"2", "4"}


@pytest.mark.parametrize("z,e,want", [
    ("你要咖啡吗", "do you want coffee", "Do you want coffee?"),
    ("你要咖啡吗", "Do you want coffee.", "Do you want coffee?"),
    ("我的伞呢", "Where is my umbrella", "Where is my umbrella?"),
    ("加一点", "Just a little", "Just a little."),
    ("没什么", "It's nothing", "It's nothing."),
    ("真的", "Really?", "Really?"),
    ("好", "", ""),
])
def test_polish(z, e, want):
    assert story.polish(z, e) == want


def writer(words):
    plan = course_engine.prepare([], {})[0] | {"policy": 152}
    api = SimpleNamespace(course_plan=plan, history={}, verified=[], correction=None, measurements={}, job=None)
    s = {"body": {"scene": "Coffee With a Friend", "words": words}, "fix": {}, "pending": {}, "fails": {}}
    s["split"] = True
    return s, api


WORDS = [["咖啡", "coffee"], ["牛奶", "milk"], ["喝", "drink"], ["加", "add"], ["一点", "a little"], ["谢谢", "thank you"]]


def test_writer_keeps_good_rows_and_gets_a_reason():
    s, api = writer(WORDS)
    rows = deepcopy(GOOD)
    rows[3] = ["要不要糖呢", "Do you want sugar"]

    def send(x):
        return dialogue_generation.accept({"dialogs": x}, s, api, (), None, "author")

    assert not send(rows)
    c = s["candidates"]["dialog1"]
    assert [bool(r) for r in c["rows"]] == [True, True, True, False] and c["by"][3] is None
    assert "NO_ENDING" in dialogue_generation.prompt(s, api.course_plan)
    assert send([GOOD[3]])
    assert s["pending"]["dialogs"]["dialogs"][:4] == GOOD


def test_command_list_is_rebuilt():
    s, api = writer(WORDS)
    assert not dialogue_generation.accept({"dialogs": LESSON1B}, s, api, (), None, "author")
    c = s["candidates"]["dialog1"]
    assert c["rows"] == [None] * 4 and "COMMAND_LIST" in c["errors"]["scene"]
    assert "COMMAND_LIST" in dialogue_generation.prompt(s, api.course_plan)


def test_timing_edit_of_an_approved_scene_is_not_blocked(monkeypatch):
    s, api = writer(WORDS)
    api.correction = {"issue": "x"}
    monkeypatch.setattr(script_state, "accept", lambda *_: True)
    # One line of an old talk that the rules of today would refuse. The other three stay as they are.
    s["candidates"] = {"dialog1": {"rows": [None, *LESSON1[1:4]], "by": [None] * 4, "errors": {}}}
    assert story.scene(LESSON1)
    assert dialogue_generation.accept({"dialogs": LESSON1[:1]}, s, api, (), None, "author")


def test_grammar_is_a_statement():
    s, api = writer(WORDS)
    s["body"]["dialogs"] = GOOD + [["牛奶在哪里", "Where is the milk?"], ["在你前面", "In front of you."],
                                  ["我再喝一点", "I'll have a little more."], ["当然可以", "Of course."]]
    from acl_factory import staged

    data = {"grammar": "Where are your six items located?", "homework": "Offer a friend a drink",
            "examples": [["我喝咖啡", "I drink coffee"], ["我不喝牛奶", "I don't drink milk"]]}

    def send(x):
        return section_repair.accept(x, "grammar", s, api, (), "author", staged.apply_section, staged.normalize)

    assert not send(data)
    assert s["slots"]["grammar"].keys() == {"homework", "examples"}
    assert send({"grammar": "Put the person first, then the verb and the object."})
    assert s["body"]["examples"][0] == ["我喝咖啡", "I drink coffee."]


def test_plan_and_inner_comma_are_accepted():
    s, api = writer(WORDS)
    rows = deepcopy(GOOD)
    rows[1] = ["好的，谢谢你。", "Yes, thank you."]
    data = {"plan": "A host offers a guest coffee.", "dialogs": rows}
    assert '"plan"' in dialogue_generation.prompt(s, api.course_plan)
    assert dialogue_generation.accept(data, s, api, (), None, "author")
    assert s["pending"]["dialogs"]["dialogs"][:4] == GOOD


def test_cut_answer_with_a_plan_is_still_usable():
    raw = '{"plan":"A guest.","dialogs":[["你好","Hello."],["请进","Come in."],["谢'
    assert dialogue_generation.prefix(raw, 4) == [["你好", "Hello."], ["请进", "Come in."]]


def test_question_word_with_ma():
    rows = deepcopy(GOOD)
    rows[0] = ["咖啡多少钱吗", "How much is the coffee?"]
    assert set(story.scene(rows)) == {"1"}


def test_two_short_sentences_fit():
    s, api = writer(WORDS)
    long = "I haven't seen it. Maybe it's on the table."
    assert dialogue_generation.row_value(["没看见，在桌子上吧", long], api.course_plan) == ["没看见在桌子上吧", long]
    with pytest.raises(ValueError):
        dialogue_generation.row_value(["没看见", "one two three four five six seven eight nine ten eleven"], api.course_plan)


def test_every_course_form_has_a_fact():
    assert set(story.FACTS) == set(course_engine.FORMS)
    for fact in story.FACTS.values():
        assert story.full_sentence(fact.rsplit(" ", 1)[-1])


def test_example_labels_are_replaced():
    from acl_factory import staged

    s, api = writer(WORDS)
    s["body"]["dialogs"] = GOOD * 2
    data = {"grammar": "Put the person first and then the verb.", "homework": "Offer a friend a drink",
            "examples": [["我喝咖啡", "I drink coffee"], ["热的牛奶", "Hot milk please"]]}
    assert "我喝茶" in section_repair.prompt(s, "grammar", api, "")
    assert not section_repair.accept(data, "grammar", s, api, (), "a", staged.apply_section, staged.normalize)
    assert s["slots"]["grammar"]["examples"][1] is None and s["slots"]["grammar"]["examples"][0]


@pytest.mark.parametrize("english", ["Where is Anna?", "Where is Mom?", "Where is Li Ming?", "Where's my tea?"])
def test_a_name_needs_no_article(english):
    rows = [["安娜在哪", english], ["她在家", "She is at home."], ["她忙吗", "Is she busy?"], ["她不忙", "She is not busy."]]
    assert story.scene(rows, story.MIN_FIRST) == {}


@pytest.mark.parametrize("z,wrong", [
    ("你想吃点什么吗", False), ("你想喝些什么吗", False), ("你还要什么吗", False), ("你想见谁吗", False), ("你想去哪玩玩吗", False), ("你有什么问题吗", False), ("你知道他是谁吗", False),
    ("你叫什么名字吗", True), ("你要吃什么吗", True), ("你去哪里吗", True), ("他是谁吗", True),
])
def test_a_question_word_may_mean_something(z, wrong):
    rows = [[z, "Really, do you?"], ["有我想问你", "Yes, I want to ask you."], ["好你说吧", "Sure, go ahead."], ["谢谢你", "Thank you."]]
    assert ("1" in story.scene(rows)) == wrong


def test_an_invitation_needs_no_question():
    rows = [["今天天气很好", "The weather is nice today."], ["我们去看电影吧", "Let's go to the movies."],
            ["好我很想去", "Sure, I'd love to go."], ["那我们走吧", "Then let's go."]]
    assert story.scene(rows) == {}
    offer = [["你好安娜", "Hello, Anna."], ["请喝茶", "Please have some tea."], ["谢谢你", "Thank you."], ["不客气", "You're welcome."]]
    assert story.scene(offer, story.MIN_FIRST) == {}
    alone = [["今天天气很好", "The weather is nice today."], ["我很喜欢北京", "I like Beijing a lot."],
             ["我也喜欢北京", "I like Beijing too."], ["好吧我们走了", "All right, we are leaving."]]
    assert "NO_REPLY" in story.scene(alone)["scene"]


def test_a_plain_question_word_with_ma_is_wrong_in_any_form():
    rows = [["你想吃什么吗", "What do you want to eat?"], ["我想吃面", "I want noodles."], ["好我也吃面", "OK, noodles for me too."], ["那我们走吧", "Then let's go."]]
    assert "DOUBLE" in story.scene(rows)["1"]
    rows[0][1] = "Would you like something to eat?"
    assert story.scene(rows) == {}


@pytest.mark.parametrize("reply", "好啊走吧 好我们走吧 没问题 对不起我很忙 今天我很忙 我很想去 谢谢你 我不想去 明天可以 我也想去 好的 太好了".split())
def test_natural_answers_to_an_invitation(reply):
    rows = [["今天天气很好", "The weather is nice."], ["我们去喝茶吧", "Let's go drink tea."], [reply, "All right."], ["我们明天见", "See you tomorrow."]]
    assert story.scene(rows, story.MIN_FIRST) == {}


@pytest.mark.parametrize("talk", ["你喝水吧|你吃饭吧|你看书吧|你去学校吧", "我们去喝茶吧|我是美国人|他有三个朋友|我有一本书"])
def test_commands_and_unrelated_lines_are_no_answer(talk):
    assert "NO_REPLY" in story.scene([[z, "Something."] for z in talk.split("|")], story.MIN_FIRST)["scene"]


@pytest.mark.parametrize("talk", ["我很累|走吧|好我们回家|好的走吧", "老师好|请坐|谢谢老师|不客气", "我很忙|我来帮你|好谢谢你|不客气", "你好|给你|谢谢你|不客气老师"])
def test_short_offers_count(talk):
    assert story.scene([[z, "Something."] for z in talk.split("|")], story.MIN_FIRST) == {}


def test_hello_does_not_end_a_talk():
    """From a real trial: thanks, you're welcome, and only then hello."""
    rows = [["你好吗", "How are you?"], ["我很好谢谢", "I am very good, thank you."], ["不客气", "You're welcome."], ["你好安娜", "Hello, Anna."]]
    assert "LATE_GREETING" in story.scene(rows, story.MIN_FIRST)["4"]


@pytest.mark.parametrize("talk", [
    "你好=Hello!|你叫什么名字=What is your name?|我叫李明=My name is Li Ming.|你好李明=Hello, Li Ming.",
    "你是安娜吗=Are you Anna?|我是安娜=Yes, I am Anna.|你好我叫李明=Hello, I'm Li Ming.|你好李明=Hello, Li Ming.",
    "你忙吗=Are you busy?|我不忙=No, I'm not busy.|老师好=Hello, teacher.|你好=Hello.",
    "你好吗=How are you?|我很好谢谢=I'm very well, thank you.|你忙吗=Are you busy?|我很忙再见=I'm busy. Goodbye.",
])
def test_a_greeting_that_fits_is_kept(talk):
    assert story.scene([x.split("=") for x in talk.split("|")], story.MIN_FIRST) == {}


@pytest.mark.parametrize("line,wrong", [("谢谢不客气", True), ("不客气谢谢你", True), ("不谢谢", False), ("谢谢你安娜", False), ("不客气李明", False)])
def test_one_person_does_not_thank_and_answer(line, wrong):
    rows = [["你要喝茶吗", "Would you like some tea?"], [line, "Thank you."], ["茶好喝吗", "Is the tea good?"], ["很好喝", "It is very good."]]
    assert ("TWO_SPEAKERS" in story.scene(rows, story.MIN_FIRST).get("2", "")) == wrong
