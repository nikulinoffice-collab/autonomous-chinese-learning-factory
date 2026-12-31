"""儿 after 孩, 会 and 点 is no syllable of its own (the owner, December 31: teach the voice to say it)."""

import re

import pytest

from acl_factory import agents, google_voice, hearing, repair, steps, written
from acl_factory.curriculum import Phrase
from acl_factory.tones import pronounced


def test_the_curl_is_written_as_r_and_son_stays_a_word():
    assert agents.reading("女孩儿") == "nǚ hái r" and agents.reading("我睡了一会儿") == "wǒ shuì le yí huì r"
    assert [agents.reading(z).split()[-1] for z in ("女儿", "婴儿", "少儿")] == ["ér"] * 3
    assert agents.reading("儿子") == "ér zi"


def test_the_voice_gets_one_syllable():
    assert 'ph="nv3 hair2 duo1"' in google_voice.ssml("nǚ hái r duō", "女孩儿多", "女孩儿多。")
    assert 'ph="nv3 er2"' in google_voice.ssml("nǚ ér", "女儿", "女儿。")


def test_the_tones_on_both_sides_of_the_curl_meet():
    assert pronounced("chà diǎn r zǒu le", "差点儿走了") == [4, 2, 5, 3, 5]


def test_the_curl_is_never_heard_alone():
    assert [(c.hanzi, c.pinyin) for c in steps.characters(Phrase("女孩儿", "nǚ hái r", "girl"))] == [("女", "nǚ"), ("孩儿", "hái r")]


@pytest.mark.parametrize(("text", "good"), [("女孩儿多", True), ("女孩多", True), ("女孩", False), ("女孩二多", False), ("男孩儿多", False)])
def test_the_recogniser_may_leave_the_curl_out(text, good):
    assert hearing.same("nǚ hái r duō", text) is good


def test_every_curl_of_the_course_is_read_so():
    for n, x in written.lessons().items():
        for z, _ in [*sum(x["talks"], []), *x["examples"], *written.extra(x)]:
            line = "".join(re.findall("[一-鿿]+", z))
            sounds = agents.reading(line).split()
            assert {m.start() for m in repair.CURL.finditer(line)} == {i for i, s in enumerate(sounds) if s == "r"}, (n, z)
