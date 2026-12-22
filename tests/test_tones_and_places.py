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


@pytest.mark.parametrize("z,want,tones", [
    ("十一点", "shí yī diǎn", [2, 1, 3]), ("一月", "yī yuè", [1, 4]), ("十一月", "shí yī yuè", [2, 1, 4]),
    ("第一个", "dì yī gè", [4, 1, 4]), ("星期一", "xīng qī yī", [1, 1, 1]), ("一百一十", "yì bǎi yī shí", [4, 3, 1, 2]),
    ("一杯茶", "yì bēi chá", [4, 1, 2]), ("一个", "yí gè", [2, 4]), ("一样", "yí yàng", [2, 4]), ("看一看", "kàn yi kàn", [4, 5, 4]),
    ("头发很长", "tóu fa hěn cháng", [2, 5, 3, 2]), ("我长大了", "wǒ zhǎng dà le", [2, 3, 4, 5]), ("校长", "xiào zhǎng", [4, 3]),
    ("慢慢地走", "màn màn de zǒu", [4, 4, 5, 3]), ("高兴地说", "gāo xìng de shuō", [1, 4, 5, 1]), ("坐地铁", "zuò dì tiě", [4, 4, 3]),
    ("你得来", "nǐ děi lái", [2, 3, 2]), ("说得好", "shuō de hǎo", [1, 5, 3]), ("我得到了", "wǒ dé dào le", [3, 2, 4, 5]),
    ("他教汉语", "tā jiāo hàn yǔ", [1, 1, 4, 3]), ("教室", "jiào shì", [4, 4]), ("两只猫", "liǎng zhī māo", [3, 1, 1]), ("只有", "zhǐ yǒu", [2, 3]),
])
def test_reading_depends_on_the_neighbours(z, want, tones):
    assert agents.reading(z) == want and pronounced(want, z) == tones


@pytest.mark.parametrize("z,part", [
    ("这只是水", "zhǐ"), ("那只是茶", "zhǐ"), ("这只猫", "zhī"), ("他长什么样", "zhǎng"), ("你长得很漂亮", "zhǎng"), ("团长来了", "zhǎng"),
    ("他得病了", "dé"), ("我得第一", "dé"), ("老师得工作", "děi"), ("今天得上班", "děi"), ("我不觉得", "de"), ("我得很早去", "děi"),
    ("教科书", "jiào"), ("家教", "jiào"), ("我去过北京", "guo"), ("我看过", "guo"), ("看过去", "guò"), ("大夫来了", "dài"), ("士大夫", "dà"),
])
def test_reading_keeps_listed_words(z, part):
    assert part in agents.reading(z).split()


@pytest.mark.parametrize("z,want", [
    ("一周一次", "yì zhōu yí cì"), ("每周一次", "měi zhōu yí cì"), ("下周一起去", "xià zhōu yì qǐ qù"), ("下周一见", "xià zhōu yī jiàn"),
    ("周一下午", "zhōu yī xià wǔ"), ("周一起床", "zhōu yī qǐ chuáng"), ("一个一个", "yí gè yí gè"), ("一点一点", "yì diǎn yì diǎn"),
    ("一天一天", "yì tiān yì tiān"), ("想一想", "xiǎng yi xiǎng"),
])
def test_number_one(z, want):
    assert agents.reading(z) == want


@pytest.mark.parametrize("z,want", [
    ("他是好学生", "tā shì hǎo xué sheng"), ("他们都会说中文", "tā men dōu huì shuō zhōng wén"), ("我家什么都有", "wǒ jiā shén me dōu yǒu"),
    ("米饭和面", "mǐ fàn hé miàn"), ("我看中文书", "wǒ kàn zhōng wén shū"), ("看中国电影", "kàn zhōng guó diàn yǐng"), ("给水果", "gěi shuǐ guǒ"),
    ("星期一下雨", "xīng qī yī xià yǔ"), ("周一下课", "zhōu yī xià kè"), ("周一起来", "zhōu yī qǐ lái"), ("这周一起来", "zhè zhōu yì qǐ lái"),
    ("去过马路", "qù guò mǎ lù"), ("好好地学习", "hǎo hǎo de xué xí"), ("很认真地学", "hěn rèn zhēn de xué"), ("贵得多", "guì de duō"),
    ("老师教学生", "lǎo shī jiāo xué sheng"), ("哪只猫", "nǎ zhī māo"), ("爱好", "ài hào"), ("少年", "shào nián"),
])
def test_course_words_come_before_the_big_dictionary(z, want):
    assert agents.reading(z) == want


def test_dictionary_words_keep_their_reading():
    from acl_factory import readings as r

    words = [z for z, rows in r.listed().items() if 2 <= len(z) <= 5 and len(rows) == len(z)]
    odd = [z for z in words if any(
        c not in "一不" and r.apart(row[0], s) for c, row, s in zip(z, r.listed()[z], r.read(z)))]
    # Course words side by side (都会, 和面) and rare bookish words.
    odd = [z for z in odd if z not in r.second()["fixed"]]
    assert len(words) > 40000 and len(odd) <= 25
    assert not {"学长", "团长", "助教", "银行", "爱好", "教学", "好奇", "首都", "长大"} & set(odd)


def test_every_pair_of_start_words_is_read_by_its_words():
    """The dictionary joined 28 pairs into another word. Each one is now also a doubt."""
    from acl_factory import readings as r, starter

    pool = [z for z, _ in starter.POOL]
    own, wrong, asked = {z: r.read(z) for z in pool}, set(), 0
    for a in pool:
        for b in pool:
            if a != b:
                now = r.read(a + b)
                asked += bool(r.doubts(a + b))
                if any(c not in "一不" and r.apart(x, y) for c, x, y in zip(a + b, own[a] + own[b], now)):
                    wrong.add(a + b)
    assert wrong <= r.KEEP and asked < 60
    assert not any(r.doubts(z) for z in pool)


def test_what_the_factory_is_not_sure_about():
    from acl_factory.readings import doubts

    assert doubts("他是好学生") == ((2, ("hào", "hǎo")),)
    assert doubts("头发很长") == ((3, ("cháng", "zhǎng")),)
    assert doubts("我还没吃") and doubts("我去过北京")
    for z in ("你好吗", "我想睡觉", "我是学生", "银行", "我很累", "一个人"):
        assert not doubts(z)


def test_only_the_number_and_the_negation_change_tone():
    """The voice heard one in doctor and not in step."""
    for z, want in (("医生", [1, 1]), ("医院", [1, 4]), ("跑步是", [3, 4, 4]), ("一部电影", [2, 4, 4, 3]), ("不去", [2, 4])):
        assert pronounced(agents.reading(z), z) == want
    from acl_factory.curriculum import Phrase
    from acl_factory.lesson_v2 import tone

    assert tone(Phrase("医生", agents.reading("医生"), "doctor")).startswith("Start high and level")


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
    return SimpleNamespace(scene=scene, rule="", words=words, approved=words, plan=None if plan is False else {"kind": "learn"})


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


@pytest.mark.parametrize("z,part", [("照片", "piàn"), ("我肚子疼", "dù"), ("温差", "chā"), ("美国都有什么", "dōu"), ("两国关系紧密", "jì")])
def test_two_dictionaries_correct_the_third(z, part):
    """The last one stays wrong, so it must at least be a doubt."""
    from acl_factory import readings as r

    assert part in agents.reading(z).split()
    if part == "jì":
        assert any("xi" in x for _, x in r.doubts(z))


@pytest.mark.parametrize("z,ch,right", [
    ("他表明了态度", "了", "le"), ("变为", "为", "wéi"), ("这件事很踏实", "踏", "tā"), ("还款", "还", "huán"),
    ("便宜行事", "便", "biàn"),
])
def test_doubts_that_were_silent(z, ch, right):
    from acl_factory import readings as r

    found = {z[i]: x for i, x in r.doubts(z)}
    assert right in found[ch]


def test_second_opinion_file_is_complete():
    from acl_factory import readings as r

    data = r.second()
    assert len(data["fixed"]) > 100 and len(data["other"]) > 3000 and "美国" in data["guard"]
    assert not set(data["other"]) & (set(data["fixed"]) | set(r.course()))
    for z, row in data["fixed"].items():
        assert all(0 <= int(i) < len(z) and s for i, s in row.items())
    assert all(len(x) == len(z) for z, rows in data["other"].items() for x in rows)


@pytest.mark.parametrize("z,want", [
    ("我用过期牛奶", "guò"), ("我用过了", "guo"), ("他太自私了", "le"), ("他说明了道理", "le"), ("我去不了", "liǎo"),
])
def test_word_that_begins_or_ends_inside_another(z, want):
    assert want in agents.reading(z).split()


def test_rule_or_known_word_inside_a_listed_word_is_a_doubt():
    from acl_factory.readings import doubts

    # A rule changed 地盘, and the taught 累 and 都 sound different inside 拖累 and 京都.
    assert "dì" in dict(doubts("它在慢慢地盘旋"))[4]
    assert dict(doubts("他拖累家人"))[2] and dict(doubts("京都"))[1]


@pytest.mark.parametrize("phrase,sound", [
    ("你吃过午饭吗", "guo"), ("吃过早饭吗", "guo"), ("你坐过火车吗", "guo"), ("你看过电影吗", "guo"), ("你说过话吗", "guo"),
    ("你吃过期的面吗", "guò"), ("我用过敏的药", "guò"), ("他说过分的话", "guò"),
])
def test_ever_after_a_verb_is_light_and_always_checked(phrase, sound):
    from acl_factory import readings as r

    at = phrase.index("过")
    assert r.read(phrase)[at] == sound
    assert dict(r.doubts(phrase))[at] == ("guo", "guò")


def test_second_dictionary_is_pinned():
    import json
    from importlib.metadata import version
    from pathlib import Path

    from acl_factory import readings as r

    data = json.loads(Path(r.__file__).with_name("second.json").read_text("utf8"))
    assert data["sources"] == {"cc-cedict": "1.2.1", "pinyin-pro": "3.29.5", "pypinyin": version("pypinyin")}
    # A dictionary of 2023 was wrong about these.
    assert r.word("牛肚") == ("niú", "dǔ") and r.word("监利")[0] == "jiàn" and r.word("闽侯")[1] == "hòu"
    assert r.word("照片")[1] == "piàn" and r.word("肚子")[0] == "dù"
