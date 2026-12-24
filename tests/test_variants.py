"""Several talks in one answer, the code takes the liveliest that passes. The request asks for two, three are taken as well. No network.

The trial of December 24 brought talks that were right and dry. The writer had counted the seven words in English and cut the
draft until it said "Name?" and "Nice.". The dry talks below are answers of that trial, the live ones were written by hand.
"""

import json
from copy import deepcopy
from pathlib import Path

import pytest
from test_after_trial import HISTORY
from test_map_lessons import course
from test_one_talk import FREE
from test_groq_writers import LARGE, QWEN
from test_starter import BLIND, FINE, OK, reply, tool  # noqa: F401
from test_trial_groq import SMALL, groq  # noqa: F401
from test_whole_lessons import LESSONS

from acl_factory import draft, section_repair, variants

HERE = Path(__file__).parent
DRY = [
    [["你好，我是李明。", "Hi, I am Li Ming."], ["你好，我是王芳。", "Hi, I am Wang Fang."], ["很高兴认识你。", "Nice to meet you."], ["很好。", "Nice."]],
    [["你好吗？", "How are you?"], ["好，你呢？", "Good. And you?"], ["好，谢谢。", "Good, thanks."], ["好。", "Good."]],
]
# Right for the code, but nobody waits for an answer.
BROKEN = [["你好，你叫什么？", "Hi, what's your name?"], ["很高兴认识你。", "Nice to meet you."], ["我叫李明。", "I'm Li Ming."], ["太好了，李明！", "Great, Li Ming!"]]


def three(a, b, c, **more):
    return {"english": ["x"] * 12, "talk_a": a, "talk_b": b, "talk_c": c, **more}


def write(tool, number, answers, calls=16, status=()):  # noqa: F811
    history, _ = course(number - 1, HISTORY)
    answers, sent, status = [*answers], [], [*status]

    def send(path, token, body):
        text = body["messages"][0]["content"]
        sent.append(text)
        if status and (code := status.pop(0)) != 200:
            return code, {"error": {"message": "Failed to validate JSON", "code": "json_validate_failed", "failed_generation": ""}}, {}
        return 200, {"model": body["model"], "usage": {"total_tokens": 9}, "choices": [
            {"finish_reason": "stop", "message": {"content": reply(answers, text)}}]}, {}

    job, _, passed = tool.trial(calls, send, list(FREE), history=history)
    return job.data(), sent, passed


def lines(data, half=0):
    return ["".join(z for z in r[0] if z not in "，。？！") for r in data["body"]["dialogs"][4 * half : 4 * half + 4]]


def bare(rows):
    return ["".join(z for z in r[0] if z not in "，。？！") for r in rows]


def test_the_english_draft_has_no_word_limit(tool):  # noqa: F811
    for number in (1, 3, 40):
        _, sent, _ = write(tool, number, [{}] * 9, calls=8)
        draft, chinese = sent[0].split("Step 1, ")[1].split("Step 2, ")
        assert "at most" not in draft and "any everyday words" in draft, number
        assert "leave out" not in chinese


def test_live_talks_come_before_dry_ones():
    live = [x["dialogs"] for lesson in LESSONS.values() for x in lesson[:2]]
    ordinary = [[r.split("=") for r in line.split(" / ")] for line in (HERE / "ordinary_talks.txt").read_text().splitlines() if " / " in line]
    assert len(ordinary) > 40
    assert min(map(variants.lively, [*live, *ordinary])) > max(map(variants.lively, DRY))


def test_the_usual_pattern_counts_more_than_two_monologues():
    talks = json.loads((HERE / "labelled_talks.json").read_text())
    back = [t["rows"] for t in talks if t["good"] and t["talk"] == 1 and "你呢" in t["rows"][1][0] and "高兴" in t["rows"][3][0]]
    flat = [t["rows"] for t in talks if t["good"] and t["talk"] == 1 and all("？" not in z for z, _ in t["rows"])]
    assert len(back) > 5 and flat and min(map(variants.lively, back)) > max(map(variants.lively, flat))


@pytest.mark.parametrize("number", LESSONS)
@pytest.mark.parametrize("place", range(3))
def test_the_live_talk_is_found_wherever_it_stands(tool, number, place):  # noqa: F811
    """The same number of requests as with one talk in each answer."""
    first, second, rules = LESSONS[number]
    blind = [lambda text: BLIND(text, ("安娜累很",))] if number == 1 else []

    def among(answer, dry):
        talks = [dry, BROKEN]
        talks.insert(place, answer["dialogs"])
        return three(*talks, **{k: v for k, v in answer.items() if k != "dialogs"})

    data, sent, passed = write(tool, number, [among(first, DRY[0]), among(second, DRY[1]), rules, FINE, *blind, OK])
    assert passed and len(sent) == 5 + (number == 1), data["fix"]
    assert lines(data) == bare(first["dialogs"]) and lines(data, 1) == bare(second["dialogs"])
    if number == 1:
        # What only the refused talks say is no word of the lesson.
        assert not {"高兴", "认识"} & {z for z, _ in data["body"]["words"]}


def test_a_live_talk_that_fails_costs_no_request(tool):  # noqa: F811
    first, second, rules = LESSONS[1]
    crazy = [["你好，你叫什么？", "Hi, what's your name?"], ["我喜欢喝茶，走吧！", "I like tea, let's go!"], ["我们去商店吗？", "Shall we go to the shop?"], ["我想吃米饭吗？", "Do I want rice?"]]
    assert variants.lively(crazy) > variants.lively(first["dialogs"])
    data, sent, passed = write(tool, 1, [three(crazy, first["dialogs"], DRY[0], title=first["title"], words=first["words"]), second, rules, FINE, lambda t: BLIND(t, ("安娜累很",)), OK])
    assert passed and len(sent) == 6 and lines(data) == bare(first["dialogs"])


def test_the_best_of_three_broken_ones_is_repaired(tool):  # noqa: F811
    good = LESSONS[1][0]
    nearly = deepcopy(good["dialogs"])
    nearly[3] = ["你叫什么？", "What's your name?"]
    data, sent, _ = write(tool, 1, [three(BROKEN, nearly, BROKEN, title=good["title"], words=[]), {"dialogs": [good["dialogs"][3]]}, *[{}] * 9], calls=8)
    assert "Replace ONLY turns [4]" in sent[1] and data["dialogue_ok"] == 0


def test_other_forms_of_the_same_answer():
    talks = [LESSONS[1][0]["dialogs"], *DRY]
    flat, lists = {"dialogs": [r for t in talks for r in t]}, {"dialogs": talks}
    for answer in (flat, lists, three(*talks)):
        found = variants.options(answer)
        assert len(found) == 3 and found[0]["dialogs"] == talks[0]
    # One talk, or both talks of the lesson, are taken as before.
    assert not variants.options({"dialogs": talks[0]}) and not variants.options({"dialogs": talks[0] + talks[1]})
    assert not variants.options({"talk_a": "x", "talk_b": [["你好"]], "talk_c": None})
    assert len(variants.options(three(talks[0], [], [["你好"]]))) == 1


def talks_by_groq(groq, monkeypatch, answers):  # noqa: F811
    """What each writer was asked for: two talks or one."""
    monkeypatch.setattr(groq.time, "sleep", lambda s: None)
    monkeypatch.setattr(groq, "MINUTE", 0)
    sent, answers = [], [*answers]

    def send(path, token, body):
        text = body["messages"][0]["content"]
        sent.append((body["model"], "Write two different short talks" in text))
        out = answers.pop(0) if answers else {}
        if out == 400:
            return 400, {"error": {"message": "Failed to validate JSON. Please adjust your prompt.", "code": "json_validate_failed"}}, {}
        return 200, {"model": body["model"], "usage": {"total_tokens": 9}, "choices": [{"finish_reason": "stop", "message": {"content": json.dumps(out)}}]}, {}

    job, *_ = groq.trial(8, send, [], groq=[QWEN, LARGE, SMALL])
    return sent, job.data()


def test_after_a_cut_off_answer_the_best_writer_gets_an_easier_request(groq, monkeypatch):  # noqa: F811
    """On December 24 it lost its turn to weaker models, and five requests brought a worse talk."""
    first, second, *_ = LESSONS[1]
    sent, data = talks_by_groq(groq, monkeypatch, [400, first, second])
    assert sent[:3] == [(LARGE, True), (LARGE, False), (LARGE, False)]
    assert lines(data) == bare(first["dialogs"])


def test_the_small_model_is_asked_for_one_talk(groq, monkeypatch):  # noqa: F811
    """Its two requests for three talks both broke."""
    sent, _ = talks_by_groq(groq, monkeypatch, [{}] * 8)
    assert (LARGE, True) in sent and (SMALL, False) in sent and (SMALL, True) not in sent


def trial_answer(n):
    """What the models really wrote in the trial of 2b14192."""
    return json.loads((HERE / "measured_run3_december24.json").read_text())[str(n)]


def test_hi_costs_no_talk(tool):  # noqa: F811
    """嗨 is no word of the course. One 嗨 threw away the whole first talk, and the next five requests brought a worse one."""
    data, sent, _ = write(tool, 1, [trial_answer(2), trial_answer(10), *[{}] * 9], calls=8)
    assert lines(data) == ["你好我是李明", "你好我是王芳", "很高兴认识你", "我也很高兴"]
    assert lines(data, 1) == ["你好你好吗", "我很好你呢", "我也很好", "太好了"]
    assert "Talks" not in sent[1] and '"grammar"' in sent[2]


@pytest.mark.parametrize("line,most,out", [
    ("嗨，我是王芳。", 6, "你好，我是王芳。"), ("嗨！你好吗？", 6, "你好吗？"), ("嘿！", 6, "你好！"), ("你好，咋样？", 6, "你好，怎么样？"), ("你叫啥？", 6, "你叫什么？"),
    ("高兴认识你。", 6, "很高兴认识你。"), ("我也高兴。", 6, "我也很高兴。"), ("我也很高兴认识你。", 6, "我也很高兴。"), ("我也很高兴认识你。", 9, "我也很高兴认识你。"),
    ("很，高兴见到你。", 6, "很，高兴见到你。"), ("你高兴吗？", 6, "你高兴吗？"), ("我不高兴。", 6, "我不高兴。"), ("他高兴极了。", 8, "他高兴极了。")])
def test_what_everybody_says_becomes_what_the_course_teaches(line, most, out):
    rows = section_repair.tidy({"talk_a": [[line, "x"]], "words": [["嗨", "hi"]]}, most)
    assert rows["talk_a"][0][0].replace("。", "") == out.replace("。", "") and rows["words"] == [["嗨", "hi"]]


def test_characters_do_not_hide_a_word():
    """The writer listed 今 and 天, 谢, 咖 and 啡. Then 今天 looked like two new words."""
    rows = [["今", "today (first character)"], ["天", "day"], ["谢", "thank"], ["咖", "coffee"], ["啡", "coffee"], ["忙", "busy"], ["空", "free"]]
    assert draft.split_up(rows, ["今天忙吗", "谢谢", "去喝咖啡", "下午空吗"]) == {"今", "天", "谢", "咖", "啡"}


def test_a_special_hyphen_is_no_mistake():
    rule = "Add 吗 at sentence end to make a yes\u2011or\u2011no question."
    assert section_repair.clean(rule, "grammar") == "Add 吗 at sentence end to make a yes-or-no question."
