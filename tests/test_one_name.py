"""One person keeps one name in both talks. Real drafts of 23 December, second measurement."""

import json
from pathlib import Path

import pytest

from acl_factory import story

DRAFTS = json.loads((Path(__file__).parent / "measured_first_lesson2.json").read_text())


def talks(draft):
    rows = [[z.strip("？。！"), e] for z, e in draft["dialogs"]]
    return rows[:4], rows[4:]


@pytest.mark.parametrize("questions", [True, False])
def test_tom_is_not_anna_later_that_day(questions):
    first, second = talks(DRAFTS[1])
    assert first[1][0] == "我叫汤姆" and second[1][0] == "我叫安娜"
    errors = story.repeated(first, second, questions)
    assert "TWO_NAMES" in errors["2"] and "我叫汤姆" in errors["2"]
    assert "ASKED_BEFORE" in errors["1"]


def test_the_other_person_may_still_say_a_name():
    first = [["你叫什么", ""], ["我叫汤姆", ""], ["你好吗", ""], ["我很好", ""]]
    second = [["你好，我叫安娜", ""], ["很高兴认识你", ""], ["你忙吗", ""], ["我不忙", ""]]
    assert not story.repeated(first, second, False)
    assert set(story.repeated(second, [["我叫王芳", ""], *second[1:]], False)) == {"1"}
