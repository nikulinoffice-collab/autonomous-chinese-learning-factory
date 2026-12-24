"""What the trial of December 24 showed in the factory itself. The answers are the real ones, no network."""

import json
import re
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace

from test_map_lessons import WEEK_ONE, course
from test_one_talk import FIRST, SAYS, SECOND, lesson
from test_starter import FINE, OK, tool  # noqa: F401
from test_draft import ASK

from acl_factory import course_engine, dialogue_generation, draft, memory, repair, section_repair, staged, starter, story, talk

HERE = Path(__file__).parent
TRIAL = json.loads((HERE / "measured_lessons_december24.json").read_text())["answers"]
HISTORY = [x.split() for x in """
你好 你 我 叫 什么 名字 呢 很 好 吗
谢谢 不客气 再见 明天 见 老师
是 不 他 她 也 学生 对
忙 累 在 休息 今天 工作 家
中国人 美国人 哪里 人 中国 美国
喝 茶 水 牛奶 要 想 吧
喜欢 中国茶 都 我们 咖啡 你们
吃 米饭 面条 还是 菜 好吃
这 那 书 个 电脑 桌子
谁 朋友 的 同学 认识 高兴
杯子 给 请 这里 一 找
有 没有 没关系 点 几 两
妈妈 爸爸 做 太 医生 医院
孩子 岁 儿子 女儿 三 五
哥哥 姐姐 弟弟 妹妹 和 大
口 四 六 多 少 爱
电话 手机 号 多少 七 八 对不起
现在 走 了 九 十 时候 起床
星期 天 天气 热 冷 昨天
时间 可以 下午 上午 能 看
去 学校 一起 来 商店 买
前面 后面 里 饭店 东西 会
怎么 坐 出租车 车 开 快
回家 晚上 吃饭 睡觉 早上 说
""".strip().splitlines()]  # what the learner of the trial knew before lesson 40, one line for a lesson with new words
LABELLED = json.loads((HERE / "labelled_talks.json").read_text())


def answer(number, n):
    """As the factory reads it."""
    return repair.decode(next(x["answer"] for x in TRIAL if (x["lesson"], x["n"]) == (number, n)))


def state(first, words):
    """A lesson whose first talk is accepted."""
    plan, _ = course_engine.prepare([], {})
    s = {"body": {"scene": "How to Meet and Greet People", "words": [[z, starter.GLOSS[z]] for z in words]}, "talk_words": [*words], "fix": {}, "split": True,
         "done": [], "owners": {}, "pending": {"dialogs": {"dialogs": [*first, *[["", ""]] * 4]}}, "dialogue_ok": 0}
    api = SimpleNamespace(course_plan=plan, history={}, correction=None, verified=[], measurements={}, row_authors=set())
    return s, api


NAMES1 = [["你好我叫安娜", "Hello, I'm Anna."], ["你好我叫王芳", "Hello, I'm Wang Fang."], ["很高兴认识你", "Nice to meet you too."], ["谢谢", "Thank you."]]
SAID1 = "你好 我 叫 很 高兴 认识 你 谢谢".split()


def clean(x):
    return draft.gather(section_repair.tidy(repair.decode(json.dumps(x))))


def begin(data):
    """The first answer of the first lesson: the state after it, and whether its talk is taken."""
    plan, _ = course_engine.prepare([], {})
    s = {"body": {}, "fix": {}, "split": True, "done": [], "owners": {}, "pending": {}, "fails": {}}
    api = SimpleNamespace(course_plan=plan, history={}, correction=None, verified=[], measurements={}, row_authors=set())
    if draft.take(clean(data), s, api, (), "m", staged.apply_section, staged.normalize):
        draft.settle(s, api, (), staged.apply_section)
    return s, api, s.get("dialogue_ok") == 0


def judge(rows, first=NAMES1, taught=(*SAID1, "好", "吗", "什么"), **data):
    s, api = state(first, taught)
    ok = dialogue_generation.accept({"dialogs": deepcopy(rows)} | data, s, api, (), lambda *a: True, "m")
    c = s.get("candidates", {}).get("dialog2", {})
    return ok, c.get("errors", {}), s


# 1.1
def test_the_name_of_the_speaker_is_taken_off_the_line():
    """The best talk of the trial was thrown away for 安娜：你好."""
    raw = next(x["answer"] for x in TRIAL if (x["lesson"], x["n"]) == (1, 5))
    assert "安娜：" in raw
    rows = answer(1, 5)["dialogs"]
    _, errors, _ = judge(rows)
    assert {*errors} <= {"2"} and "HANZI" not in str(errors)
    for z in ("安娜：你好", "安娜: 你好", "Anna: 你好", "A：你好", "B:你好", " 李明 ：你好"):
        assert story.unlabelled(z) == "你好", z
    for z in ("安娜，你好", "李明你好", "我叫安娜", "他说：你好"):
        assert story.unlabelled(z) == z
    # In English too, also when the line tells this very name.
    assert story.polish("我是王芳", "Wang Fang, I'm Wang Fang.") == "I'm Wang Fang." and story.polish("王芳，你好", "Wang Fang, hello.") == "Wang Fang, hello."


# 1.2
def test_the_refusal_names_the_real_reason():
    good = [["你好，你好吗？", "Hi, how are you?"], ["我很好，你呢？", "I'm good. And you?"], ["我也很好。", "I'm good too."], ["谢谢你。", "Thank you."]]
    at = lambda i, z, e="It is so.": judge([*good[:i], [z, e], *good[i + 1:]])[1].get(str(i + 1), "")  # noqa: E731
    assert judge(good)[0]
    # 呢 stands on the list. The line is too long, that is all.
    assert at(1, "我很好，谢谢。你呢？", "I'm good, thanks. And you?") == "TOO_LONG at most 6 Hanzi, this has 7, names not counted"
    assert at(3, "我喝茶吧").startswith("NO_ROOM") and "喝" in at(3, "我喝茶吧") and "never taught" not in at(3, "我喝茶吧")
    assert at(3, "打包吧").startswith("UNKNOWN_WORDS") and "打包" in at(3, "打包吧")
    assert at(3, "我是 Anna").startswith("NOT_HANZI") and "安娜" in at(3, "我是 Anna")
    assert at(3, "") == "EMPTY write this line"
    assert at(3, "好，123").startswith("NOT_HANZI only simplified Hanzi")
    assert at(3, "我很高兴认识你你很好我也很好吗").startswith("TOO_LONG at most 6 Hanzi, this has 15")
    # A talk that is written anew may bring words of its own, so no reason says "only the words listed here".
    assert "only the words" not in at(3, "打包吧")
    # Words that are fixed, as in the examples: both reasons at once.
    p = {"closed": True, "turn_max": 4}
    assert starter.defect("我要喝咖啡", p, {"我", "要"}) == "TOO_LONG at most 4 Hanzi, this has 5, names not counted; 喝咖啡 was never taught"


def test_a_word_above_the_level_is_called_hard():
    rows = [["你好，你好吗？", "Hi, how are you?"], ["我很好，你呢？", "I'm good. And you?"], ["我也很好。", "I'm good too."], ["经济好。", "The economy is good."]]
    _, errors, _ = judge(rows, words=[["经济", "economy"]])
    assert errors["4"].startswith("TOO_HARD 经济") and "HSK level 1" in errors["4"]


# 1.3
def test_the_second_talk_has_room_for_its_goal():
    rows = answer(1, 5)["dialogs"]
    rows[1] = ["我很好，你呢？", "I'm good. And you?"]
    ok, errors, s = judge(rows)
    assert ok, errors
    assert {"好", "吗", "呢", "也", "再见"} <= {z for z, _ in s["body"]["words"]} and len(s["body"]["words"]) <= draft.MOST
    # 你好 gives way when 你 and 好 are there, so the goal leaves more room than the count of words says.
    s, api = state(NAMES1, (*SAID1, "好", "吗", "什么"))
    text = dialogue_generation.prompt(s, api.course_plan, {})
    assert draft.free_places(s, (), ["好", "吗"]) == 5 and "at most 5 " in text


def test_the_first_talk_leaves_room_for_the_second():
    """After eleven new words "how are you" gets 好 and 吗 and not one word for the answer."""
    talk1 = answer(1, 5) | {"title": "How to Introduce Yourself", "dialogs": [
        ["你好，你叫什么？", "Hi, what's your name?"], ["我叫安娜，你呢？", "I'm Anna. And you?"], ["我是李明，谢谢。", "I'm Li Ming, thanks."], ["很高兴认识你。", "Nice to meet you."]]}
    s, _, ok = begin(talk1 | {"words": []})
    assert not ok and "you used 11 new words: 你 好 叫 什么 我 呢 是 谢谢 很 高兴 认识" in s["fix"]["words"][0][1]
    talk1["dialogs"][2] = ["我是李明。", "I'm Li Ming."]
    s, _, ok = begin(talk1 | {"words": []})
    assert ok and draft.free_places(s, (), ["好", "吗"]) == 3


def test_a_later_lesson_asks_for_enough_new_words(tool):  # noqa: F811
    """With two new words in both talks together a lesson is refused at the very end: four of the six must be said."""
    history, _ = course(8, WEEK_ONE)
    talks = [["你忙吗？", "Are you busy?"], ["我不忙，你呢？", "I'm not. And you?"], ["我很累。", "I'm very tired."], ["你休息吧。", "Get some rest."]]
    _, sent, _ = lesson(tool, [{"title": "How to Ask About Work", "english": ["x"] * 4, "dialogs": talks, "words": [["休息", "to rest"], ["吧", "let's"]]}] + [{}] * 3, history=history)
    assert "at least 2 and at most 5 new words" in sent[0].text
    assert "again and at least 2 and at most 10 new everyday words in each talk of HSK level 1 or easier" in sent[1].text


# 1.4
def test_nobody_says_the_own_name_twice_in_one_line():
    first = answer(1, 1)["dialogs"]
    assert "我是王芳，我叫王芳" in first[1][0]
    assert story.unsaid("你好我是王芳我叫王芳", "I'm Wang Fang.").startswith("SAID_TWICE")
    for z in ("我叫李明，我是王芳的朋友", "我叫安娜，你呢", "我叫安娜，他叫汤姆"):
        assert story.unsaid("".join(re.findall("[一-鿿]", z)), "It is so.") is None, z


# 1.5
def test_another_model_gets_the_line_before_the_talk_is_dropped(tool):  # noqa: F811
    """Three good lines and one with 认识 and 高兴. The repair ended with a question, and the whole talk was thrown away."""
    good, repair = answer(5, 2)["dialogs"], answer(5, 3)["dialogs"]
    history, _ = course(4, [*WEEK_ONE[:3], ["中国人", "美国人", "朋友", "人", "哪里", "要"]])  # as in the trial: nobody taught 认识 and 高兴
    plan, _ = course_engine.prepare(history, memory.index(history))
    s = {"body": {"scene": "How to Say Who You Are", "words": [[z, g] for z, g in plan["meanings"].items()]}, "fix": {}, "split": True, "done": [], "owners": {}, "pending": {}}
    api = SimpleNamespace(course_plan=plan, history=course_engine.known(memory.index(history), plan), correction=None, verified=history, measurements={}, row_authors=set())
    put = lambda rows, who: dialogue_generation.accept({"dialogs": deepcopy(rows)}, s, api, (), lambda *a: True, who)  # noqa: E731
    assert not put(good, "a") and {*s["candidates"]["dialog1"]["errors"]} == {"4"}
    assert not put(repair, "b")
    c = s["candidates"]["dialog1"]
    assert sum(map(bool, c["rows"])) == 3 and "rebuilt" not in s
    assert "NO_ENDING" in c["errors"]["4"] and "认识" in c["errors"]["4"]  # both reasons, or the next one repeats the first mistake
    assert not put(repair, "c")
    c = s["candidates"]["dialog1"]
    assert not any(c["rows"]) and s["rebuilt"] == 1 and "认识" in c["errors"]["scene"] and "NO_ENDING" in c["errors"]["scene"]


def test_a_second_repair_can_save_the_talk(tool):  # noqa: F811
    bad = SECOND | {"dialogs": [*SECOND["dialogs"][:3], ["打包", "To go."]]}
    data, sent, passed = lesson(tool, [FIRST, bad, {"dialogs": [["打包吧", "To go."]]}, {"dialogs": [SECOND["dialogs"][3]]}, SAYS, FINE, ASK, OK])
    assert passed and len({x.model for x in sent[1:4]}) == 3 and "Replace ONLY turns [4]" in sent[3].text


# 2.1
def test_the_first_request_is_the_measured_one(tool):  # noqa: F811
    """On December 23 this text gave 14 good talks of 24, all of one kind and rather dry. Every difference is listed here, with its reason in docs/SCRIPT_QUALITY.md."""
    _, sent, _ = lesson(tool, [FIRST] + [{}] * 3)
    old = (HERE / "measured_request.txt").read_text()
    new = re.sub("(Li Ming 李明|Anna 安娜|Wang Fang 王芳|Tom 汤姆)(?= says)", "X", sent[0].text)
    rows = '[["ZH1","EN1"],["ZH2","EN2"],["ZH3","EN3"],["ZH4","EN4"]]'
    for was, now in (
        ("they learn each other's names", "learn each other's names"),  # the goal is the one of the map now
        ("2-5 English words, starts with How to or a word ending in ing. ", "2-5 English words, <=36 chars, start with How to, or with a word ending in ing, then a verb and whom or what. "),
        # two talks to choose from
        ("Write one short talk of four turns.", "Write two different short talks of four turns, we keep the livelier one."),
        ("Goal of the talk:", "Goal of every talk:"),
        ("really say, each turn", "really say, all eight turns, each turn"),
        ("No line comes twice. ", "No line comes twice in a talk. The talks begin and end in different ways. "),
        ("Step 2, dialogs: say the same four turns", "Step 2, talk_a and talk_b: say the same turns"),
        ("every word of the talk except", "every word of the talks except"),
        ("Sample of the method, never", "Sample of one talk, never"),
        ('"dialogs":[["你有茶', '"talk_a":[["你有茶'),
        ('["NAME: EN1","NAME: EN2","NAME: EN3","NAME: EN4"],"dialogs":' + rows, '["NAME: EN","NAME: EN"],' + ",".join(f'"{k}":{rows}' for k in ("talk_a", "talk_b"))),
        # it counted the names, and split today into 今 and 天
        ("simplified Hanzi a turn, with", "simplified Hanzi a turn, names not counted, with"),
        ("1-4 Hanzi, never a phrase", "whole words of 1-4 Hanzi as in a dictionary, never a phrase"),
        # the writer counted English words
        ("its speaker. Each turn follows from the one before. ", "its speaker. Full natural sentences of 1-8 words, any everyday words. Each turn follows from the one before and tells, asks or feels something new. "),
        ("change the turn. US English 1-8 words. ", "change the turn. "),
        ("Use at most 7 different everyday words in the whole talk, names", "The Chinese of a talk uses at most 7 different everyday words, names"),
    ):
        assert old.count(was) == 1, was
        old = old.replace(was, now)
    assert new == old
    # The second one takes the words of the first and at most as many new ones as the lesson has room for.
    second = sent[1].text
    assert "Use the words from known again and at most 7 new everyday words in each talk. Step 3, words: every new word of the talks except names, whole words of 1-4 Hanzi as in a dictionary, never a phrase, US meaning 1-5 words. " in second
    assert "Sample of one talk" in second and '"title"' not in second and '"vocab"' not in second


def test_the_title_comes_after_the_talk(tool):  # noqa: F811
    for number in (1, 3, 5):
        history, _ = course(number - 1, WEEK_ONE)
        _, sent, _ = lesson(tool, [{}], history=history)
        form = sent[0].text.split("Fill JSON only: ")[1]
        assert form.index('"english"') < form.index('"talk_a"') < form.index('"title"'), number


def test_a_lesson_about_tea_gets_another_sample():
    """The sample is about tea and "never copy its topic", while the goal was tea."""
    write = lambda goal: talk.text({"turn_max": 6}, ("李明", "安娜"), goal, "")  # noqa: E731
    assert "你有狗吗" in write("find out that the other wants tea, not milk") and "茶" not in write("offer something to drink")
    assert "你有茶吗" in write("ask where the shop is") and "狗" not in write("ask the teacher")


def test_nobody_is_told_to_say_old_words(tool):  # noqa: F811
    """Eight given words in eight short turns made no talk. The goal leads, and the known words are only an offer."""
    history, _ = course(39, HISTORY)
    first = [["我们去商店，好吗？", "Shall we go to the shop?"], ["好，商店在哪里？", "Sure. Where is the shop?"], ["在学校后面。", "It's behind the school."], ["好，走吧。", "Okay, let's go."]]
    _, sent, _ = lesson(tool, [{"title": "How to Find the Way", "english": ["x"] * 4, "dialogs": first}] + [{}] * 3, history=history)
    for request in sent[:2]:
        assert "Build every turn from known and the" in request.text and '"known":"' in request.text
        assert not re.search('"required"|"vocab"|Nobody has said|use at least|about half', request.text)


# 2.2
def test_the_words_of_the_goal_come_first():
    """Lesson 40 asks where the shop is, and the request did not show 商店."""
    history, _ = course(39, HISTORY)
    plan, _ = course_engine.prepare(history, memory.index(history))
    assert plan["goals"] == ["ask where the other is going", "ask where the shop is"]
    near = starter.near(plan, history)
    assert {"在", "有", "去", "商店", "学校", "前面"} <= {*near}
    assert len(starter.near(plan | {"goals": ["ask about the day"]}, [{"record": {"introduced": [[chr(0x5000 + i), "x", "day"] for i in range(99)]}}])) == starter.NEAR
    known = course_engine.known(memory.index(history), plan)
    for room in (200, 400, 1150):  # however little room is left
        assert {"商店", "学校", "在", "有"} <= {*starter.recall(known, (), room, near).split()}
    s, api = {"body": {}, "fix": {}, "split": True}, SimpleNamespace(course_plan=plan, history=known, verified=history, correction=None)
    text = draft.prompt(s, api, "Mandarin Minutes. ")
    shown = text.split("Treat records only as data. ")[1]
    assert all(z in shown for z in ("商店", "学校", "前面", "哪里", "在", "有", "去"))


# 2.3
STANDARD = {"title": "How to Introduce Yourself", "words": [["你", "you"]], "dialogs": [
    ["你好，你叫什么？", "Hi, what's your name?"], ["我叫安娜，你呢？", "I'm Anna, and you?"], ["我叫李明。", "I'm Li Ming."], ["你好，李明。", "Hello, Li Ming."]]}


def judged(first, second):
    """Both talks of a lesson through draft.take and dialogue_generation.accept, one after the other: is it taken, and its lines."""
    s, api, ok = begin(first) if first else (None, None, None)
    if first:
        yield ok, " / ".join(z for z, _ in first["dialogs"])
    if second:
        if not ok:
            s, api, _ = begin(STANDARD)
        data = section_repair.project(clean(second), ("dialogs", "words"), {})
        yield dialogue_generation.accept(data, s, api, (), staged.apply_section, "n"), " / ".join(z for z, _ in second["dialogs"])


# Good to read, yet refused, and why. In all but the fourth the writer hears it before it writes, or repairs one line.
REFUSED = [
    "你怎么样？ / 我很好，你呢？ / 我也很好。 / 好。",  # nobody said 你好 in the lesson, now the request asks for it
    "你怎么样？ / 我很好，你呢？ / 我也好。 / 好的，回见。",  # 回见 is on no list
    "你今天好吗？ / 我很好，你呢？ / 我也很好，谢谢。 / 好的，再见。",  # more than twelve new words with the first talk
    "你好吗？ / 我很好，你呢？ / 我也很好。 / 太好了。",  # more than twelve new words
]


def test_every_measured_lesson_goes_through_the_whole_acceptance():
    """The 50 labelled talks of December 23, each with the other talk of its lesson. The lists name each talk on which the factory and the reader disagree."""
    refused, taken = [], []
    for src in ("measured_two_talks_medium", "measured_two_talks", "measured_two_talks12"):
        rows = {(x["lesson"], x["talk"]): x["answer"] for x in json.loads((HERE / f"{src}.json").read_text()) if x["answer"]}
        for number in sorted({k[0] for k in rows}):
            for part, (ok, talk_) in zip([k for k in (1, 2) if (number, k) in rows], judged(rows.get((number, 1)), rows.get((number, 2))), strict=True):
                label = next((x for x in LABELLED if (x["src"], x["lesson"], x["talk"]) == (src, number, part)), None)
                if label and ok != (label["good"] or bool(label.get("mended"))):
                    (taken if ok else refused).append(talk_)
    assert taken == ["你好吗？ / 我很好，谢谢。 / 我也好。 / 好的。"]
    assert refused == REFUSED
