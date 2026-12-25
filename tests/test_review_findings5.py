"""Ten findings of the review of December 24 about the map. Every rule meets real Chinese sentences here. No network."""

import json
import re
from pathlib import Path

import pytest
from test_map_lessons import WEEK_ONE, run
from test_starter import FINE, OK, scene_state, tool  # noqa: F401

from acl_factory import agents, course_engine, course_map, dialogue_generation, draft, hsk, readings, repair, section_repair, starter, story

LIMIT = (0, 8, 9, 10, 11, 12, 13)
SENTENCES = [row.split(" | ") for row in (Path(__file__).parent / "rule_sentences.txt").read_text().splitlines() if row[0] != ";"]
RULES = {step + 1: (course_map.weeks()[step // 7]["level"], x["rule"]) for step in range(7 * len(course_map.weeks())) if (x := course_map.lesson(step))["rule"]}


def test_every_rule_of_the_map_has_sentences():
    assert [int(n) for n, *_ in SENTENCES] == [*RULES] and len(RULES) == 163
    assert all(len(good.split(" / ")) > 1 for _, good, _ in SENTENCES)


@pytest.mark.parametrize("number,good,bad", SENTENCES)
def test_right_sentences_pass_every_check(number, good, bad):
    """1, 2, 8 and 9: lessons 137, 151 and 460 could never end, and a character inside another word counted as the rule."""
    level, rule = RULES[int(number)]
    limit, lines = LIMIT[level], [z.rstrip("？") for z in good.split(" / ")]
    for z, asked in zip(lines, good.split(" / "), strict=True):
        assert len(z) <= limit, z
        known = {*course_map.pieces(rule), *(w for w in course_map.words(z) if hsk.level(w) <= level + 1)}
        assert not readings.unclear(z, known), (z, agents.reading(z))
        assert story.unsaid(z, "Is it so?" if asked.endswith("？") else "It is so.") is None and story.full_sentence(z), z
    assert course_map.exemplified(rule, lines, limit) == [], course_map.shapes(rule)
    # The writer ends a sentence with a mark, and pauses inside it.
    assert course_map.exemplified(rule, [z + "。" for z in lines], limit) == [] and all(story.full_sentence(z + "。") for z in lines)
    for z in bad.split(" / "):
        assert not course_map.shown(rule, z), (z, course_map.tagged(z))


@pytest.mark.parametrize("z,want", [
    ("他说得很好", "tā shuō de hěn hǎo"), ("我得走了", "wǒ děi zǒu le"), ("他得了第一名", "tā dé le dì yī míng"), ("他工作得很努力", "tā gōng zuò de hěn nǔ lì"),
    ("他高兴得跳了起来", "tā gāo xìng de tiào le qǐ lái"), ("他开心得跳起来", "tā kāi xīn de tiào qǐ lái"), ("便宜得多", "pián yi de duō"), ("你得多喝水", "nǐ děi duō hē shuǐ"),
    ("我去过北京", "wǒ qù guo běi jīng"), ("他参加过比赛", "tā cān jiā guo bǐ sài"), ("时间过得很快", "shí jiān guò de hěn kuài"), ("我们过马路", "wǒ men guò mǎ lù"),
    ("我还没去", "wǒ hái méi qù"), ("我要还书", "wǒ yào huán shū"), ("他还给我打电话", "tā hái gěi wǒ dǎ diàn huà"), ("请还给我", "qǐng huán gěi wǒ"),
    ("两只猫", "liǎng zhī māo"), ("我只喝水", "wǒ zhǐ hē shuǐ"), ("这种花", "zhè zhǒng huā"), ("他种花", "tā zhòng huā"),
    ("妈妈高兴地说", "mā ma gāo xìng de shuō"), ("我用不着", "wǒ yòng bù zháo"), ("门开着", "mén kāi zhe"), ("为了你", "wèi le nǐ"), ("他当选为班长", "tā dāng xuǎn wéi bān zhǎng"),
    ("他穿着红衣服", "tā chuān zhe hóng yī fu"), ("把手给我", "bǎ shǒu gěi wǒ"), ("衣服很脏", "yī fu hěn zāng"), ("那个教堂很大", "nà ge jiào táng hěn dà"),
    ("一场足球比赛", "yì chǎng zú qiú bǐ sài"), ("他受过教育", "tā shòu guo jiào yù"), ("出了事", "chū le shì"),
    ("我早来为的是见你", "wǒ zǎo lái wèi de shì jiàn nǐ"), ("他努力工作为的是孩子", "tā nǔ lì gōng zuò wèi de shì hái zi"), ("他工作为我们大家", "tā gōng zuò wèi wǒ men dà jiā"), ("他被称为老师", "tā bèi chēng wéi lǎo shī"),
])
def test_the_words_around_a_character_decide_its_reading(z, want):
    assert agents.reading(z) == want


def test_a_reading_that_nothing_decides_stays_a_doubt():
    known = [*"我他你走过还只得街条这朋友", "看得", "朋友"]
    for z in ("他走过这条街", "我还朋友"):
        assert readings.unclear(z, known), z


# 3. Everyday words of the syllabus were refused as new words.
@pytest.mark.parametrize("z", "便宜 中午 还 号 分 只 包子 中学 教室 长 间 过 得".split())
def test_a_word_of_the_syllabus_is_read_as_printed_there(z):
    assert not readings.unclear(z)


def test_every_word_of_the_syllabus_can_be_taught():
    for z, level in hsk.table().items():
        if 0 < level < 7 and repair.straight(z) == z and z != "嗯":
            assert not readings.unclear(z) and agents.reading(z), z


def test_the_card_and_the_lines_of_a_new_word_have_one_reading():
    assert readings.unclear("我有两只猫", ["我", "有", "两", "猫", "只"], ["只"]) == "只"
    s, api = scene_state()
    s["body"]["words"] += [["只", "only"], ["有", "have"], ["两", "two"], ["猫", "cat"]]
    rows = [["你好", "Hello."], ["我有两只猫", "I have two cats."], ["我叫李明", "I'm Li Ming."], ["你叫什么", "What's your name?"]]
    dialogue_generation.accept({"dialogs": rows}, s, api, (), None, "m")
    assert s["candidates"]["dialog1"]["errors"] == {"2": readings.UNCLEAR % "只"}


# 4. Words that no list has.
def test_everyday_words_outside_the_syllabus():
    assert [hsk.level(z) for z in ("没", "英语", "没问题", "哪里", "一点")] == [1] * 5
    assert hsk.too_hard(["可乐", "橙汁", "茶"], 1) == [] and hsk.too_hard(["可乐", "橙汁", "薯条"], 1) == ["薯条"]
    assert hsk.too_hard(["认", "识", "饕餮"], 1) == ["认", "识", "饕餮"]


# 5. The way after three useless drafts refused easy words and forced a grammar word.
def test_the_words_of_the_fallback_follow_the_syllabus():
    p = {"hsk": 1, "starter": starter.extend({"kind": "learn", "limit": 8}, [])["starter"]}
    rows = [[z, "x"] for z in ("哥哥", "姐姐", "星期", "你", "我", "吃", "什么")]
    known = {"吗", "是", "很", "好", "叫"}
    assert not {"哥哥", "姐姐", "星期"} <= {*p["starter"]["open"]}
    assert starter.topic_defects(p, "How to Talk about Family", rows, (), known) == {}
    found = starter.topic_defects(p, "How to Talk about Family", [*rows[:5], ["十块", "ten yuan"], ["经济", "economy"]], (), known)
    assert "phrase" in found["words[5]"] and "too hard here: 经济" in found["words[6]"]
    # After the map only the start list says what is easy.
    assert "is not in open" in starter.topic_defects({"starter": p["starter"]}, "How to Talk about Family", rows, (), known)["words[0]"]


def test_the_fallback_asks_for_what_it_accepts():
    step = 7
    from test_map_lessons import course

    history, mem = course(step, WEEK_ONE)
    plan, _ = course_engine.prepare(history, mem)
    api = type("Api", (), {"course_plan": plan, "history": mem, "correction": None, "verified": history})()
    text = section_repair.prompt({"body": {}, "fix": {}, "drafts": draft.TRIES}, "words", api, "")
    assert "from open or other everyday ones of HSK level 1 or easier" in text and "copied from open" not in text and "At least one from grammar" not in text


# 6. The voice says one syllable for every character: nǎr became nǎ ér.
def test_the_curled_ending_is_written_out():
    pairs = {"你去哪儿": "你去哪里", "這兒": "这里", "我一点儿也不累": "我一点也不累", "有点儿贵": "有点贵", "一会儿见": "一会见", "我们一块儿去": "我们一起去", "小孩儿": "小孩", "玩儿": "玩"}
    assert {z: repair.simplify(z) for z in pairs} == pairs
    for z in ("女儿", "儿子", "这儿子", "儿童", "幼儿园", "婴儿", "托儿所", "小儿子"):
        assert repair.simplify(z) == z
    assert repair.decode('{"dialogs":[["你在哪儿？","Where are you?"]]}') == {"dialogs": [["你在哪里？", "Where are you?"]]}
    rules = json.dumps([r for w in course_map.weeks() for r in w["rules"]], ensure_ascii=False)
    assert "儿" not in rules


# 7. Only the first draft was asked to show the rule.
def ruled(talk2, more=()):
    talk1 = [["你好，你叫什么？", "Hello, what's your name?"], ["我是李明，你呢？", "I'm Li Ming. And you?"], ["我是安娜。", "I'm Anna."], ["你好，安娜。", "Hello, Anna."]]
    rule = {"grammar": "是 links two nouns in a simple sentence.", "homework": "Tell a friend who you are", "examples": [["我是学生", "I'm a student."], ["她是老师", "She is a teacher."]]}
    return [{"title": "How to Say Your Job", "dialogs": talk1}, {"dialogs": talk2}, *more, rule, FINE, OK]


PLAIN = [["李明，他忙吗？", "Li Ming, is he busy?"], ["他不忙。", "No, he isn't."], ["谢谢你。", "Thank you."], ["不客气，再见。", "You're welcome. Goodbye!"]]
OTHER = [["安娜，你累吗？", "Anna, are you tired?"], ["我不累，谢谢。", "I'm not tired, thanks."], ["老师忙吗？", "Is the teacher busy?"], ["很忙，再见。", "Very busy. Goodbye!"]]
SHOWS = [["李明，他是中国人吗？", "Li Ming, is he Chinese?"], ["他不是中国人。", "No, he isn't Chinese."], ["谢谢你。", "Thank you."], ["不客气，再见。", "You're welcome. Goodbye!"]]


def test_the_second_talk_shows_the_rule_too(tool):  # noqa: F811
    data, sent, passed, *_ = run(tool, ruled(PLAIN, [{"dialogs": SHOWS}]), 4, WEEK_ONE)
    assert passed and [z for z, _ in data["body"]["dialogs"][4:]] == [re.sub("[，。？]", "", z) for z, _ in SHOWS]
    assert "RULE nobody shows A 是 B, one turn must use it" in sent[2]


def test_a_rule_shown_in_one_talk_is_enough_after_two_refusals():
    rule, s = {"pattern": "A 是 B", "forms": [["是"]]}, {}
    shows = [["我是李明", ""], ["你好", ""]]
    for _ in range(2):
        assert dialogue_generation.ruleless(rule, s, "dialog2", shows, PLAIN)["scene"].startswith("RULE")
    assert dialogue_generation.ruleless(rule, s, "dialog2", shows, PLAIN) == {}
    # Without the rule in the other talk nothing passes, however often it is tried.
    for _ in range(4):
        assert dialogue_generation.ruleless(rule, s, "dialog1", OTHER, PLAIN)
    # A shorter line for the video must not take the rule away.
    assert dialogue_generation.ruleless(rule, {}, "dialog1", OTHER, PLAIN, ["2"]) == {"2": "RULE nobody shows A 是 B, one turn must use it"}
    assert dialogue_generation.ruleless(rule, {}, "dialog1", SHOWS, PLAIN, ["2"]) == {}


# 2. Three long words do not fit into one sentence.
def test_the_examples_share_a_long_rule():
    level, rule = RULES[460]
    assert course_map.spread(rule, LIMIT[level]) and [n for n, (k, r) in RULES.items() if course_map.spread(r, LIMIT[k])] == [460]
    assert course_map.exemplified(rule, ["首先要多听", "其次要多说"], 11) == [1]  # 最后 is missing
    assert course_map.exemplified(rule, ["要多听", "首先要听其次要说"], 11) == [0]


# 10. Questions the code took for statements, and statements it took for questions.
def test_questions_with_a_doubled_word():
    for z in ("你喜欢不喜欢茶", "你认识不认识他", "你喜不喜欢茶", "你是否同意", "如何去车站", "他为何没来", "你去还是不去"):
        assert story.asks(z) and story.unsaid(z, "Is it so?") is None, z
    for z in ("我什么也没说", "你说什么就是什么", "谁都知道", "不管谁来", "还是去医院吧", "什么菜都好吃"):
        assert not story.asks(z), z
    assert story.unsaid("我喜欢茶", "Do you like tea?").startswith("NO_QUESTION")


def test_labels_are_no_sentences():
    for z in ("妈妈的书", "红色的衣服", "热的茶", "三个苹果", "桌子上的书", "漂亮的花"):
        assert not story.full_sentence(z), z


def test_the_free_words_of_a_rule_include_those_of_its_pattern():
    """虽然 + fact, 但是 or 但: the text named 但 and the check refused it as unknown."""
    assert {"虽然", "但是", "但"} <= {*course_map.pieces(RULES[166][1])}
    assert {"把", "一下"} <= {*course_map.pieces(RULES[355][1])}


# 1. The whole way through the factory of three lessons that could never end. The answers are written by hand.
@pytest.mark.parametrize("step,title,talk1,talk2,grammar,examples", [
    (136, "How to Praise Good Chinese",
     [["你的中文说得真好", "Your Chinese is really good."], ["谢谢，我说得最慢", "Thanks, I'm the slowest speaker."], ["学中文有意思吗", "Is learning Chinese fun?"], ["很有意思，我学得很快", "It's fun, and I learn fast."]],
     [["机票你买得贵吗", "Was your plane ticket expensive?"], ["不贵，我买得很早", "No, I bought it very early."], ["天晴时你开得快吗", "Do you drive fast when it is sunny?"], ["不快，上楼我很慢", "No, and I'm slow going upstairs."]],
     "得 after a verb says how well something is done.",
     [["她唱得很好", "She sings very well."], ["这条写得没意思", "This one is written boringly."]]),
    (150, "How to Talk about Trips",
     [["你自己去过北京吗", "Have you ever been to Beijing alone?"], ["去过，那里很舒服", "Yes, it's very comfortable there."], ["你吃过北京的肉吗", "Have you ever had Beijing meat?"], ["吃过，我还记得", "I have, I still remember it."]],
     [["你买过这条裤子吗", "Have you ever bought these pants?"], ["买过，花了五块钱", "I have, they cost five yuan."], ["妈妈让你买过吗", "Did your mom ever let you buy them?"], ["没有，她不喜欢", "No, she doesn't like them."]],
     "过 after a verb says that somebody has done it at least once.",
     [["我没自己做过饭", "I have never cooked by myself."], ["他八点起来过", "He once got up at eight."]]),
    (459, "How to Plan Your Evening",
     [["你晚上是否写日记", "Do you write in your diary at night?"], ["首先吃晚餐，其次写日记", "First I have dinner, second I write in my diary."], ["最后呢，你做什么", "And last, what do you do?"], ["最后我说晚安", "Last, I say good night."]],
     [["怎么找一个好日子", "How do I find a good day?"], ["首先看月份，其次看日期", "First look at the month, second at the date."], ["最后呢，看什么", "And last, what do I look at?"], ["最后看日常工作", "Last, look at your daily work."]],
     "首先 opens a list of points that go in order.",
     [["首先要多听，其次要多说", "First listen a lot, second speak a lot."], ["最后要多写", "Last, write a lot."]]),
])
def test_a_lesson_about_a_small_word_can_be_finished(tool, step, title, talk1, talk2, grammar, examples):  # noqa: F811
    answers = [{"title": title, "dialogs": talk1}, {"dialogs": talk2}, {"grammar": grammar, "homework": "Tell a friend about your day", "examples": examples}, FINE, OK, OK]
    data, sent, passed, plan, _ = run(tool, answers, step)
    assert passed and len(sent) == 5, sent[-1]
    said = "".join(z for z, _ in data["body"]["dialogs"])
    assert len(data["body"]["words"]) == 8 and all(z in said for z, _ in data["body"]["words"]) and data["body"]["grammar"] == grammar
