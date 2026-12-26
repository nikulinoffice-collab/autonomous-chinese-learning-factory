import pytest
from acl_factory import agents, art, google_voice, order, punctuation, timing, tones
from acl_factory.curriculum import Phrase
from acl_factory.lesson_v2 import Line


@pytest.mark.parametrize("text, expected", [
    ("二百八，行不行？", "èr bǎi bā xíng bu xíng"),
    ("不会，一会就好。", "bú huì yí huì jiù hǎo"),
    ("公司还给她房间，每个月有奖励。", "gōng sī hái gěi tā fáng jiān měi gè yuè yǒu jiǎng lì"),
    ("菜单上写着，凉了不补偿。", "cài dān shàng xiě zhe liáng le bù bǔ cháng"),
])
def test_pauses(text, expected):
    z = punctuation.bare(text)
    assert punctuation.voiced(text, agents.reading(z)) == expected


def test_tone_groups():
    p = Phrase("我可以", "wǒ kě yǐ", "")
    assert art.heard(p, p.pinyin.split()) == [3, 2, 3]
    assert "wo3 ke2 yi3" in google_voice.ssml(p.pinyin, p.hanzi, p.hanzi)
    assert tones.pronounced("zhǎn lǎn guǎn", "展览馆") == [2, 2, 3]


@pytest.mark.parametrize("level, first, days, start", [(4,323,14,(.92,.644)), (5,624,21,(.92,.74))])
def test_ramp(level, first, days, start):
    rows = [order.training(level, n) for n in range(first, first+days)]
    assert rows[0][:2] == start
    assert rows[-1] == (1,.82,0)
    assert all(a[0]<b[0] and a[1]<b[1] and a[2]>=b[2] for a,b in zip(rows,rows[1:]))
    assert order.training(level, first+days) == rows[-1]


def test_pause_after_second_hearing_only():
    def gap(echo, extra):
        line = Line("你", "slow", gap=4, phrase=True, echo=echo, extra_rest=extra)
        return timing.pause([(line, 5)], 0, False, False, True)
    assert gap(2, 8)==gap(2,0)+8
    assert gap(1,8)==gap(1,0)
