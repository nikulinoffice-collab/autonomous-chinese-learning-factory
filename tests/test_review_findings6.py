"""Eleven findings of the review of December 24 about words, talks and readings. No network."""

import json
import re
from pathlib import Path

import pytest
from test_starter import scene_state

from acl_factory import agents, dialogue_generation, draft, grammar_lab, hsk, memory, readings, starter, story

ROOT = Path(memory.__file__).parent


def rows(text):
    """今天星期几？=What day is it? / 星期三。=Wednesday."""
    return [["".join(re.findall("[一-鿿]", z)), e] for z, e in (x.split("=") for x in text.split(" / "))]


# 1
def test_a_word_of_the_syllabus_is_a_word_and_no_phrase():
    _, api = scene_state()
    api.history = [*api.history, *"不 用 错 打 电话 他 们 但 是 就 只 可 过".split()]
    said = [["不用", "no need to"], ["不错", "pretty good"], ["打电话", "make a call"], ["地铁", "subway"], ["他们", "they"], ["但是", "but"], ["就是", "exactly"]]
    assert set(draft.listed_words(said, api)) == {z for z, _ in said}
    # A phrase is no word, also when every part of it is easy.
    for z in ("我很好", "不好", "叫什么", "喝茶吗", "不喝茶", "我也好"):
        assert hsk.table().get(z) is None and draft.phrases([z], [*z, "什么", "喝", "茶"]) == [z], z
    known = {"不", "用", "错", "打", "电话", "吗", "什么"}
    p = {"hsk": 1, "starter": starter.extend({"kind": "learn", "limit": 8}, [])["starter"]}
    found = starter.topic_defects(p, "How to Make a Call", [["不用", "no need to"], ["打电话", "make a call"], ["不错", "pretty good"]], (), known)
    assert not any("phrase" in why for why in found.values()), found


def test_no_word_of_the_syllabus_is_refused_as_a_phrase():
    """151 words of HSK 1 to 6 were, as soon as their parts were known."""
    table = hsk.table()
    for level in range(1, 7):
        known = [z for z, n in table.items() if n <= level]
        for z in (z for z in known if table[z] == level):
            assert draft.phrases([z], [w for w in known if w != z], draft.COUNTED) == [], z


# 2
@pytest.mark.parametrize("z,e", [
    ("好我们在学校见面", "Great, let's meet at school."), ("明天见", "Good, let's meet tomorrow."), ("好我们开会吧", "Great, let's start the meeting."),
    ("我很高兴我们在开会", "I'm glad we are in a meeting."), ("好八点见", "Great, meet you at eight."), ("好我去车站接你", "Good to meet at the station, I'll pick you up."),
])
def test_a_meeting_is_not_nice_to_meet_you(z, e):
    assert story.unsaid(z, e) is None


@pytest.mark.parametrize("e", ["Nice to meet you.", "Nice to meet you too.", "Great to finally meet you!", "Nice meet you.", "It was nice meeting you.", "Hi, I'm very glad to meet you, Anna."])
def test_the_set_phrase_is_still_checked(e):
    assert "很高兴认识你" in story.unsaid("很好你", e) and story.unsaid("很高兴认识你", e) is None and story.unsaid("我也很高兴", e) is None


# 3
KNOWN = [z for z, n in hsk.table().items() if n]


@pytest.mark.parametrize("z,want", [
    ("他背着书包", "tā bēi zhe shū bāo"), ("树倒了", "shù dǎo le"), ("衣服干了", "yī fu gān le"), ("我数了三个", "wǒ shǔ le sān gè"),
    ("我量一下", "wǒ liáng yí xià"), ("我重做一次", "wǒ chóng zuò yí cì"),
    ("我背单词", "wǒ bèi dān cí"), ("我倒茶", "wǒ dào chá"), ("你在干什么", "nǐ zài gàn shén me"), ("这个数很大", "zhè ge shù hěn dà"),
    ("书包很重", "shū bāo hěn zhòng"), ("请把音量调小", "qǐng bǎ yīn liàng tiáo xiǎo"), ("他摔倒了", "tā shuāi dǎo le"), ("我把包落在车上了", "wǒ bǎ bāo là zài chē shàng le"),
    ("猜中了", "cāi zhòng le"), ("第二行", "dì èr háng"), ("你帮我看一下孩子", "nǐ bāng wǒ kān yí xià hái zi"), ("他待在家", "tā dāi zài jiā"), ("孩子长着黑头发", "hái zi zhǎng zhe hēi tóu fa"), ("房间是空的", "fáng jiān shì kōng de"), ("你有空吗", "nǐ yǒu kòng ma"),
])
def test_a_character_with_two_readings_is_never_read_wrong_in_silence(z, want):
    assert agents.reading(z) == want and not readings.unclear(z, KNOWN), agents.reading(z)


def test_what_the_neighbours_do_not_show_is_asked_again():
    # Fell down or poured out, dry or done, treats or stays: the line has to say more. The same for a word this lesson teaches.
    for z, ch in (("他倒了", "倒"), ("昨天干了", "干"), ("他落在后面", "落"), ("他背着他的朋友", "背"), ("他调到这里", "调")):
        assert ch in readings.unclear(z, KNOWN) and ch in readings.unclear(z, KNOWN, [ch]), z
    # The card of the lesson says dào, pour. The line may not say dǎo.
    assert readings.unclear("树倒了", KNOWN, ["倒"]) == "倒" and not readings.unclear("我倒茶", KNOWN, ["倒"])
    # Every character with two sounds has its rules or is always asked again.
    assert {z for z in readings.BESIDE if z not in readings.twice()} <= {"卡", "好"}, "a rule for a character with one sound"


def test_the_writing_code_and_its_data_are_part_of_the_version():
    """draft.py, talk.py and simplified.json were not: a lesson half done went on under the old rules."""
    import ast

    listed = (ROOT / "memory.py").read_text()
    # They make sound and pictures, or run the machine. None of them says what a script may contain.
    other = set("advert art audio_qc aura curriculum directed google_voice hearing lesson_budget motion pathway quota recovery steps studio timing tones watchdog yunxi".split())
    modules, seen, todo = {p.stem for p in ROOT.glob("*.py")}, set(), ["staged"]
    while todo:
        if (name := todo.pop()) not in seen:
            seen.add(name)
            for n in ast.walk(ast.parse((ROOT / f"{name}.py").read_text())):
                if isinstance(n, ast.ImportFrom) and n.level == 1:
                    todo += {n.module or a.name for a in n.names} & modules
    files = {f"{m}.py" for m in seen - other}
    data = {x for f in files for x in re.findall(r'with_name\("([\w.]+)"\)', (ROOT / f).read_text())}
    assert {"draft.py", "talk.py"} <= files and "simplified.json" in data
    assert sorted(f for f in files | data if f'"{f}"' not in listed) == []

# The refusals below were found by reading. These talks look for others like them.
TALKS = [x for x in (Path(__file__).parent / "ordinary_talks.txt").read_text().splitlines() if x[0] != ";"]


@pytest.mark.parametrize("text", TALKS)
def test_an_everyday_talk_is_not_refused(text):
    lines, plan, easy = [], {"limit": 13, "turn_max": 13, "closed": True, "stage": 3}, ["没", *(z for z, n in hsk.table().items() if n < 5)]
    for x in text.split(" / "):
        lines.append(dialogue_generation.row_value(x.split("="), plan))
        assert starter.misnamed(*lines[-1]) is None and not readings.unclear(lines[-1][0], easy), x
    assert story.scene(lines) == {}


# 5
@pytest.mark.parametrize("text", [
    "今天星期几？=What day is it today? / 星期三。=Wednesday. / 明天几号？=What's the date tomorrow? / 八号。=The eighth.",
    "今天几月几号？=What's the date today? / 三月五号。=March fifth. / 星期几？=What day is it? / 星期天。=Sunday.",
    "现在几点？=What time is it? / 八点半。=Half past eight. / 银行几点开门？=When does the bank open? / 九点。=At nine.",
    "苹果多少钱？=How much are the apples? / 三块钱。=Three yuan. / 香蕉多少钱？=How much are the bananas? / 五块钱。=Five yuan.",
    "妈妈生日几月几号？=When is Mom's birthday? / 五月八号。=May eighth. / 星期几？=What day is that? / 星期六。=A Saturday.",
])
def test_a_short_answer_belongs_to_its_question(text):
    assert story.scene(rows(text)) == {}


def test_what_answers_a_question():
    for ask, e, z in (("你喝什么", "What do you drink?", "咖啡"), ("你怎么去", "How do you go?", "坐车"), ("你喝茶吗", "Do you drink tea?", "喝"), ("茶还是咖啡", "Tea or coffee?", "咖啡"),
                      ("你在做什么", "What are you doing?", "看书"), ("妈妈多大", "How old is Mom?", "五十")):
        assert story.replies([ask, e], z), z
    for ask, e, z in (("我的茶杯在哪", "Where is my teacup?", "拿杯子"), ("你要咖啡吗", "Do you want coffee?", "倒咖啡"), ("现在几点", "What time is it?", "关门"), ("喝茶", "Drink tea.", "喝")):
        assert not story.replies([ask, e], z), z


def test_a_list_of_commands_is_still_no_talk():
    text = "加糖=Add sugar. / 倒咖啡=Pour coffee. / 开始浸泡=Start soaking. / 加牛奶=Add milk."
    assert "COMMAND_LIST" in story.scene(rows(text))["scene"]
    text = "水热吗？=Is the water hot? / 加糖=Add sugar. / 倒咖啡=Pour coffee. / 开始浸泡=Start soaking."
    assert set(story.scene(rows(text))) & {"3", "4", "scene"}


# 6
@pytest.mark.parametrize("z,e", [
    ("谁都可以来吗", "Can anyone come?"), ("什么都有吗", "Do they have everything?"), ("你什么都吃吗", "Do you eat everything?"),
    ("什么时候都行吗", "Is any time okay?"), ("哪儿都行吗李明", "Is anywhere okay, Li Ming?"), ("谁都可以来，好不好", "Anyone can come, okay?"),
])
def test_everybody_may_be_asked_about(z, e):
    z = z.replace("，", "")
    assert story.asks(z) and story.unsaid(z, e) is None
    assert "1" not in story.scene([[z, e], ["可以谢谢你", "Sure, thank you."], ["我们明天去吧", "Let's go tomorrow then."], ["好的明天见", "Okay, see you tomorrow."]])


def test_everybody_alone_asks_nothing():
    for z in ("谁都可以来", "我什么都不想吃", "不管谁来", "还是去医院吧", "我怎么都不懂"):
        assert not story.asks(z), z


# 7
@pytest.mark.parametrize("z,e", [
    ("你还是不舒服吗", "Are you still feeling bad?"), ("还是要去吗", "Do you still have to go?"), ("你想好去哪儿了吗", "Did you decide where to go?"),
    ("你学过怎么做饭吗", "Did you learn how to cook?"), ("他还是学生吗", "Is he still a student?"), ("你今天还是很忙吗", "Are you still busy today?"),
    ("你问他去哪儿了吗", "Did you ask him where he went?"), ("你决定买什么了吗", "Have you decided what to buy?"), ("工作还是很忙吗", "Is work still busy?"),
    ("你看见谁了吗", "Did you see anyone?"), ("要带什么吗", "Should I bring anything?"), ("你知道他喝茶还是咖啡吗", "Do you know whether he drinks tea or coffee?"), ("天气还是很冷吗", "Is the weather still cold?"),
])
def test_a_question_word_inside_a_clause_keeps_its_ma(z, e):
    assert not story.asked_twice(z, e)


@pytest.mark.parametrize("z,e", [
    ("你喝茶还是咖啡吗", "Do you drink tea or coffee?"), ("你喝茶还是喝咖啡吗", "Do you drink tea or coffee?"), ("茶还是咖啡吗", "Tea or coffee?"),
    ("你今天去还是明天去吗", "Are you going today or tomorrow?"), ("你是学生还是老师吗", "Are you a student or a teacher?"), ("你去还是不去吗", "Are you going or not?"),
    ("你想吃什么吗", "What do you want to eat?"), ("你叫什么吗", "What's your name?"), ("他是谁吗", "Who is he?"), ("你去哪里吗", "Where are you going?"),
    ("你怎么去吗", "How do you go?"), ("你有没有猫吗", "Do you have a cat?"), ("你问谁吗", "Who do you ask?"), ("你会做什么吗", "What can you do?"),
    ("你们都去哪儿吗", "Where are you all going?"),
])
def test_two_ways_of_asking_are_still_refused(z, e):
    assert story.asked_twice(z, e)


# 8
@pytest.mark.parametrize("text", [
    "李明在家吗=Is Li Ming home? / 我去看看=I'll go and check.", "王芳来吗=Is Wang Fang coming? / 我问问=I'll ask.", "李明在吗=Is Li Ming there? / 我就是=I am he.",
    "王芳去学校吗=Is Wang Fang going to school? / 我去问问=I'll go and ask.", "李明在家吗=Is Li Ming home? / 等一下我去叫=Wait, I'll call him.",
    "安娜会来吗=Will Anna come? / 我给你打电话=I'll call you.",
])
def test_a_person_may_be_asked_about(text):
    assert not story.wrong_person(*rows(text))


@pytest.mark.parametrize("text", [
    "王芳回家吗=Is Wang Fang going home? / 我回家=I'm going home.", "安娜喜欢茶吗=Does Anna like tea? / 我很喜欢茶=I like tea a lot.",
    "李明忙吗=Is Li Ming busy? / 我不忙=I'm not busy.", "李明有狗吗=Does Li Ming have a dog? / 我有狗=I have a dog.", "王芳去吗=Is Wang Fang going? / 我去=I'm going.",
    "李明是学生吗=Is Li Ming a student? / 我是学生=I'm a student.", "李明在家吗=Is Li Ming home? / 我在家=I'm home.",
])
def test_nobody_is_asked_about_himself_by_name(text):
    assert story.wrong_person(*rows(text))


# 9
def test_dates_ages_and_prices_need_no_verb():
    for z in "今天星期三 明天三月五号 妈妈三十岁 苹果三块钱 一共三十块 今天几号 现在八点半 苹果多少钱 弟弟今年八岁 哥哥一米八 茶五块钱一杯 明天周六 今天五月二十号星期六".split():
        assert story.full_sentence(z), z
    for z in "星期三 三月五号 三十岁 三块钱 早上八点 明天上午九点 去年三月 上个星期三 妈妈的书 红色的衣服 热的茶 三杯茶 两个朋友".split():
        assert not story.full_sentence(z), z


# 10
def test_the_blind_test_shows_the_pauses_of_the_writer():
    s, api = scene_state()
    s["body"] |= {"grammar": "不 goes before the verb", "examples": [["不我是学生", "No, I'm a student."], ["我不喝茶我喝水", "I don't drink tea, I drink water."]]}
    s["marks"] = {"不我是学生": "不，我是学生", "我不喝茶我喝水": "我不喝茶，我喝水"}
    s["rule"] = {"point": "不", "broken": "我喝不茶我喝水", "text": s["body"]["grammar"], "paused": "我喝不茶，我喝水"}
    text = grammar_lab.question(s, lambda x: json.dumps(x, ensure_ascii=False))
    shown = json.loads(re.search(r"Sentences (\{.*?\})", text)[1])
    # Nothing but the mistake itself may tell the broken sentence from the others.
    assert sorted(shown.values()) == sorted(["不，我是学生", "我不喝茶，我喝水", "我喝不茶，我喝水"])
    wrong = next(int(k) for k, z in shown.items() if z == "我喝不茶，我喝水")
    assert grammar_lab.answer({"wrong": [wrong], "rule_true": True}, s, lambda x: json.dumps(x, ensure_ascii=False))["verdict"] == "PASS"


# 11
def test_a_call_begins_with_hello():
    call = "喂？=Hello? / 你好，我找李明。=Hello, I'm looking for Li Ming. / 他不在家。=He's not home. / 好，谢谢。=Okay, thanks."
    assert story.scene(rows(call), story.MIN_FIRST) == {}
    assert "NO_QUESTION" in story.unsaid("你好", "Hello?")
