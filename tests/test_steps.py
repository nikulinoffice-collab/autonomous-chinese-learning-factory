"""The owner after the fifth trial video, December 25: every character is taken apart, in the order of the talk,
and there are small steps between a word and a sentence."""

from dataclasses import replace

import pytest

from acl_factory import directed, order, script_qa, steps, tale
from acl_factory.curriculum import Phrase
from acl_factory.lesson_v2 import lesson_script
from test_free_length import unit_of
from test_written_lessons import LESSONS


@pytest.fixture
def unit(monkeypatch):
    return unit_of(monkeypatch)


def test_every_character_is_heard_alone_in_the_order_of_the_talk(unit):
    blocks = lesson_script(1, unit)
    explained = [[x.card.hanzi for x in blocks[i] if x.card] for i in order.TALKS.words]
    assert explained == [["你", "好", "叫", "什么", "我", "王芳", "呢", "李明"], ["吗", "很", "也"]]
    said = "".join(p.hanzi for scene in unit.scenes for p in scene)
    alone = {x.text for i in order.TALKS.words for x in blocks[i] if x.phrase and len(x.text) == 1}
    assert {*said} == alone
    row = [(x.text, x.style) for x in blocks[2] if x.phrase]
    k = row.index(("什", "part"))
    assert row[k : k + 4] == [("什", "part"), ("么", "part"), ("什么", "model"), ("什么", "slow")]


def test_a_name_is_introduced_where_the_course_first_says_it():
    first = {}
    for x in LESSONS:
        text = "".join(row[0] for talk in x["talks"] for row in talk)
        for z in steps.NAMES:
            if z in text:
                first.setdefault(z, x["number"])
    assert first == {z: n for n, names in steps.MEET.items() for z in names}


def test_a_light_word_is_said_inside_a_short_piece(unit):
    blocks = lesson_script(1, unit)
    small = {x.of.hanzi: x.text for i in order.TALKS.words for x in blocks[i] if x.style == "step"}
    assert small == {"呢": "你呢", "吗": "你好吗"}


def test_a_beginner_climbs_to_the_sentence(unit):
    blocks = lesson_script(1, unit)
    row = [x.text for x in blocks[3] if x.phrase]
    assert row[:4] == ["叫什么", "你叫什么", "你好你叫什么", "你好你叫什么"]
    made = [x.text for i in (3, 7) for x in blocks[i] if x.style == "step"]
    assert len(made) <= steps.MOST and len(made) == len({*made})
    higher = lesson_script(1, replace(unit, plan={**unit.plan, "level": 2}))
    assert [[x.text for x in higher[i] if x.style == "step"] for i in (3, 7)] == [["你叫什么"], ["你好吗"]]
    from acl_factory.punctuation import shown

    assert all(shown(x.phrase) == x.text for b in blocks for x in b if x.style in steps.STYLES)
    # A step is new to the mouth, so it is slow.
    step = next(x for x in blocks[3] if x.style == "step")
    assert directed.spoken(step) > 1.3 * directed.spoken(replace(step, style="model"))


def test_words_are_asked_in_short_sentences(unit):
    blocks = lesson_script(1, unit)
    asked = [[x.text for x in blocks[i] if x.style == "question"] for i in order.TALKS.repeat[:2]]
    for i in order.TALKS.repeat[:2]:
        assert min(j for j,x in enumerate(blocks[i]) if x.style == "question") > max(j for j,x in enumerate(blocks[i]) if x.echo)
    assert asked == [["I'm Li Ming.", "Hello, Li Ming."], ["I'm fine too!"]]


def test_the_learner_sees_how_his_own_answer_begins(unit):
    hints = [x.hint for b in lesson_script(1, unit) for x in b if x.hint]
    assert hints == ["You: 我叫 ___", "You: 我很 ___"]


def test_the_english_of_the_first_lesson(unit):
    lines = [x.text for b in lesson_script(1, unit) for x in b if not x.phrase]
    assert any("two third tones" in x and "second tone" in x for x in lines) and "I'm fine. And you?" in lines
    assert "Your homework, in Chinese. Tell a friend how you feel today." in lines


def test_only_pieces_of_approved_lines_are_heard(unit):
    blocks = lesson_script(1, unit)
    i, j = next((i, j) for i, b in enumerate(blocks) for j, x in enumerate(b) if x.style == "step")
    for bad in (Phrase("叫谁", "jiào shéi", ""), Phrase("叫什么", "jiào shén mē", "")):
        wrong = [list(b) for b in blocks]
        wrong[i][j] = replace(blocks[i][j], text=bad.hanzi, phrase=bad)
        with pytest.raises(ValueError, match="unapproved"):
            script_qa.audit(1, wrong, unit)


def test_every_reading_has_its_own_recording():
    """生 is light in 先生 and full in 医生, 行 has two sounds. One file for both would say one of them wrong."""
    from acl_factory import google_voice, yunxi
    from acl_factory.lesson_v2 import Line

    def part(p, word):
        return Line(p.hanzi, "part", phrase=p, of=word, pace=0.8)

    words = tale.phrases([("先生", "sir"), ("医生", "doctor"), ("银行", "bank")])
    walk = tale.phrases([("行", "all right")])[0]
    row = [part(c, w) for w in words for c in steps.characters(w)]
    rows = yunxi.script([[*row, Line("行", "model", phrase=walk, pace=0.8)]])
    assert {k: v[0] for k, v in rows.items() if k[0] in "生行"} == {"生/sheng": "sheng", "生/shēng": "shēng", "行/háng": "háng", "行": "xíng"}
    assert len({directed.key(x) for x in row}) == len(row)
    assert 'ph="hang2">行<' in google_voice.ssml(rows["行/háng"][0], "行/háng".split("/")[0], rows["行/háng"][1])
    assert [p.pinyin for p in steps.characters(Phrase("一下", "yí xià", ""))] == ["yī", "xià"]


def test_words_stand_in_the_order_of_the_sentence():
    assert steps.place("动物", "我去动物园看动物了", ["动物园"]) == 6 and steps.place("好", "你好你叫什么", ["你"]) == 1


def test_a_vague_word_is_asked_with_its_sentence(unit):
    """The owner: "To be called" and "Also" are hard to understand without a phrase."""
    also = next(p for p in unit.words if p.hanzi == "也")
    from acl_factory.lesson_v2 import Line

    ask = lambda p: [Line(f"The word for “{p.gloss}”.", "question"), Line(p.hanzi, phrase=p)]  # noqa: E731
    talk = unit.scenes[1]
    assert order.within(also, talk, ask)[0].text == "The word for “also”, as in “I'm fine too!”"
    you = next(p for p in unit.words if p.hanzi == "你")
    assert order.within(replace(you, gloss="be you"), [unit.scenes[0][0]], ask)[0].text.endswith("name?”")
    assert directed.aloud(order.within(also, talk, ask)[0].text) == "The word for: also, as in: I'm fine too!"
    tired = Phrase("累", "lèi", "tired")
    assert order.within(tired, talk, ask)[0].text == "The word for “tired”."


def test_the_translation_of_a_long_step_fits_the_screen():
    """A piece carries the English of its whole sentence, and that needs two rows. Found on lessons 371 to 1750."""
    from PIL import Image, ImageDraw

    from acl_factory import art

    p = Phrase("两个人说了一个小时谁也不同意谁的观点", "liǎng gè rén shuō le yí gè xiǎo shí shéi yě bù tóng yì shéi de guān diǎn", "They talk for an hour, and neither agrees with the other's view.", "两个人说了一个小时，谁也不同意谁的观点")
    art.vocab(ImageDraw.Draw(Image.new("RGB", (1280, 720))), steps.half(p)[0], -1, None, 1)


def test_tone_explanations_respect_the_recording_and_breaks():
    assert "rising second tone" in order.tone_tip([order.hello()]).text
    assert order.tone_tip([Phrase("你好", "nǐ hǎo", "You, good.", "你，好")]) is None
    assert order.tone_tip([Phrase("我很好", "wǒ hěn hǎo", "")]) is None
    assert "fourth tone" in order.tone_tip([Phrase("不是", "bù shì", "")]).text
    assert order.tone_tip([Phrase("步行", "bù xíng", "")]) is None


def test_private_first_lesson_still_has_a_bounded_budget(unit, monkeypatch):
    from acl_factory import advert, aura, course_preview, directed, google_voice

    assert course_preview.first_plan()[0].scene == unit.scene
    full = course_preview.first_budget(unit)
    monkeypatch.setattr(advert, "belongs", lambda *args: False)
    without_ad = course_preview.first_budget(unit)
    ad_cost = sum(len(directed.aloud(line.text)) for line in advert.LINES)
    assert 0 < full["aura"] <= 2500 and full["aura"] - without_ad["aura"] == ad_cost
    assert full["google"] == without_ad["google"] <= google_voice.BATCH
    monkeypatch.setattr(aura, "LIMIT", 1)
    with pytest.raises(ValueError, match="first lesson budget exceeded"):
        course_preview.first_plan()


def test_teaser_uses_the_locked_next_lesson_even_across_levels(unit):
    for n in (1, 105, 182, 322, 623, 1148, 1749):
        assert LESSONS[n]["title"] in order.next_lesson(n)
    assert "finished the course" in order.next_lesson(1750)


def test_examples_are_not_all_presented_as_the_same_rule(unit):
    from types import SimpleNamespace
    # Lessons 19 and 40 had such a second example until December 29.
    for row, expected in (
        ({"grammar": "不 goes right before the word it denies.", "examples": [["我不认识他。", "I don't know him."], ["我没有中文书。", "I don't have a Chinese book."]]}, "different negative"),
        ({"grammar": "在 says at which place a known thing is.", "examples": [["我的手机在桌子下。", "My phone is under the table."], ["学校前边有很多车。", "There are many cars in front of the school."]]}, "known object"),
    ):
        example = SimpleNamespace(rule=row["grammar"], examples=tale.phrases(row["examples"]))
        point = SimpleNamespace(hanzi=row["grammar"][0])
        assert expected in order.rule_text(example, point)
    with pytest.raises(ValueError, match="missing from examples"):
        order.rule_text(unit, SimpleNamespace(hanzi="地铁"))
