"""Found on December 25, when the readings of all sentences were compared with two other dictionaries."""

import pytest

from acl_factory import readings

RIGHT = [
    ("他吸着果汁填写文件", "着", "zhe"),
    ("那请站得近一点", "得", "de"),
    ("看书和找人聊天哪个好", "哪", "nǎ"),
    ("送了一个月得来的", "得", "dé"),
    ("奶奶很好奇想点一下看看", "奇", "qí"),
    ("奶奶很好奇想点一下看看", "好", "hào"),
    ("老师和妈妈手拉着手", "着", "zhe"),
    ("应该从哪里着手", "着", "zhuó"),
    ("弟弟说想学生物", "生", "shēng"),
    ("她是学生", "生", "shēng"),
    # One way in every lesson and in the book, as the syllabus writes them (December 29).
    ("他是小学生", "生", "shēng"),
    ("他在那里做饭", "里", "lǐ"),
    ("牛奶在那边", "边", "biān"),
    ("你有几个孩子", "个", "gè"),
    ("那个人是谁", "个", "ge"),
    ("那是什么书", "是", "shì"),
    ("那是谁的杯子", "是", "shì"),
    ("他说那是我的", "是", "shì"),
    ("这不公平", "不", "bù"),
    ("这不重要", "不", "bú"),
    ("你的房间大不大", "不", "bu"),
    ("你早上吃不吃东西", "不", "bu"),
    ("这不是茶", "不", "bú"),
    ("他高兴得不得了", "不", "bù"),
    ("城市归省管", "省", "shěng"),
    ("为弟弟和他的太太", "为", "wèi"),
    ("为以后的孩子", "为", "wèi"),
    ("上旬还没过", "没", "méi"),
    ("他还不会倒车", "倒", "dào"),
    ("他滑倒了", "倒", "dǎo"),
    ("里面睡着一家小动物", "着", "zhe"),
    ("孩子睡着了", "着", "zháo"),
    ("节目跟得上潮流", "得", "de"),
    ("没有人想得起来", "得", "de"),
    ("我得上班", "得", "děi"),
    ("不了我还很忙", "了", "le"),  # No, thanks. Lesson 7, found on December 29 against the printed book.
    ("我来不了", "了", "liǎo"),
]


@pytest.mark.parametrize(("line", "z", "sound"), RIGHT, ids=lambda x: x)
def test_the_voice_says_what_a_teacher_says(line, z, sound):
    assert readings.read(line)[line.index(z)] == sound


def test_the_card_of_a_word_sounds_like_the_talk():
    assert readings.heard("只", ["养了一只猫", "只有吃饭的时候才懂"]) == "zhī"
    assert readings.heard("空", ["周末有空吗"]) == "kòng"
    assert readings.heard("过", ["你去过北京吗"]) is None and readings.heard("一", ["一个人"]) is None
