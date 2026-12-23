"""Seven mistakes found by the second code review on December 23. Each test failed before its repair."""

import json
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from test_draft import AGAIN, ASK, GRAMMAR, MEET, whole
from test_first_topic import DRINKS, LARGE
from test_groq_writers import QWEN, budget
from test_starter import FINE, OK, run, tool  # noqa: F401

from acl_factory import dialogue_generation, draft, free_routes, gateway, model_routing, punctuation, section_repair, staged, starter, story

pytestmark = pytest.mark.usefixtures("anygoal")


# 1. The real way of an error from Groq to the code, not a stand-in for it.
def answer(monkeypatch, status, error):
    conn = Mock()
    conn.getresponse.return_value.status = status
    conn.getresponse.return_value.headers = {}
    conn.getresponse.return_value.read.return_value = error if isinstance(error, bytes) else json.dumps(error).encode()
    monkeypatch.setattr(gateway.http.client, "HTTPSConnection", lambda *a, **k: conn)
    return conn


@pytest.mark.parametrize("error,failure", [
    ({"error": {"code": "json_validate_failed", "message": "x", "failed_generation": "PRIVATE"}}, "output"),
    ({"error": {"message": "Failed to generate JSON. Please adjust your prompt. PRIVATE"}}, "output"),
    ({"error": {"message": "Invalid schema for response_format PRIVATE"}}, None),
    (b"<bad>", None), (["PRIVATE"], None),
])
def test_broken_json_of_groq_is_seen_in_production(monkeypatch, error, failure):
    answer(monkeypatch, 400, error)
    api = budget(gateway.post, monkeypatch, QWEN, LARGE)
    api.shape = {"examples": [["ZH", "EN"]]}
    api.edit_limit = 150
    with pytest.raises(gateway.Denied, match="http_400"):
        model_routing.invoke(api, free_routes.GROQ, LARGE, "JSON", "grammar")
    assert api.failure == failure
    assert "PRIVATE" not in json.dumps(gateway.post("api.groq.com", "/", "stub", {})[1])


def test_other_refusals_of_groq_stay_empty(monkeypatch):
    for status in (401, 429, 500):
        answer(monkeypatch, status, {"error": {"code": "json_validate_failed"}})
        assert gateway.post("api.groq.com", "/", "stub", {})[:2] == (status, {})


# 2. The room that is offered is the room that is there.
def talk_state(words, first, **errors):
    pairs = [[z, starter.GLOSS[z]] for z in words.split()]
    s = {"body": {"scene": "How to Say Your Name", "words": pairs}, "talk_words": words.split(), "fix": {}, "split": True, "done": [],
         "pending": {"dialogs": {"dialogs": [[z, "x"] for z in first] + [["", ""]] * 4}}, "dialogue_ok": 0,
         "candidates": {"dialog2": dialogue_generation.empty() | {"errors": errors}}}
    plan = {"limit": 8, "turn_max": 8, "closed": True, "goal": "g", "starter": {"done": [], "open": []}}
    return s, plan, SimpleNamespace(course_plan=plan, history={}, correction=None)


def test_a_writer_who_takes_what_is_offered_is_never_refused(eight):
    first = ["你好吗", "我很好", "你好吗", "我很好"]
    s, plan, _ = talk_state("你 好 吗 我 很 叫 什么 名字", first)
    text = dialogue_generation.prompt(s, plan, {})
    assert "Cover missing targets" not in text and '"uncovered"' not in text  # it cannot do both
    free = draft.free_places(s)
    assert free == 3 and f"use at most {free} different words" in text and '"said":"你 好 吗 我 很"' in text
    offered = text.split('"may_add":"')[1].split('"')[0].split()
    # Any three words outside the first talk, from either list, in any order.
    for pick in (["叫", "什么", "名字"], ["叫", *offered[:2]], offered[:3], [offered[5], "名字", offered[9]]):
        s, plan, api = talk_state("你 好 吗 我 很 叫 什么 名字", first)
        for z in pick:
            draft.admit("我" + z, s, api)
            s["candidates"]["dialog2"]["rows"][pick.index(z)] = ["我" + z, "x"]
            assert not starter.unknown("我" + z, dialogue_generation.vocabulary(s, api)), (pick, z)


def test_hello_counts_once(eight):
    """你好 brings no 你 and 好 along, and 你好吗 does not say 你好."""
    s, plan, api = talk_state("你 好 你好 家 能 水果 狗 九", ["能家", "狗能", "九狗", "家狗"])
    assert draft.free_places(s) == 4
    for i, z in enumerate(["人", "也", "你好", "面"]):
        draft.admit(z, s, api)
        s["candidates"]["dialog2"]["rows"][i] = [z, "x"]
        assert not starter.unknown(z, dialogue_generation.vocabulary(s, api)), z
        assert len(s["body"]["words"]) <= draft.MOST
    s, *_ = talk_state("你 好 你好 吗", ["你好吗"] * 4)
    assert draft.said(s, draft.spoken(s), ()) == ["你", "好", "吗"]


def test_hello_gives_its_place_away(eight):
    s, *_ = talk_state("你 好 你好 吗 我 很 叫 他", ["你好", "你好吗", "我很好", "你叫王芳"])
    assert draft.said(s, draft.spoken(s), ()) == ["你", "好", "你好", "吗", "我", "很", "叫"] and draft.free_places(s) == 2
    assert "你好" not in draft.offer(talk_state("你 好 吗", [""])[0], {})


def test_missing_words_are_still_asked_for_when_nothing_else_may_join():
    s, plan, _ = talk_state("你 好 吗 我 很 叫 什么 名字", ["你好吗", "我很好"] * 2)
    s["body"]["examples"] = []  # the grammar is built on these words
    text = dialogue_generation.prompt(s, plan, {})
    assert "Cover missing targets" in text and '"uncovered":["叫","什么","名字"]' in text and "may_add" not in text


# 3. The reason names a word, but does not refuse it.
def test_the_reason_does_not_hide_the_words_it_asks_for():
    s, plan, _ = talk_state("你 我 吗 是 老师 不", ["你是老师吗", "我是老师"] * 2)
    offer = lambda why: draft.offer(s, {}, [why])  # noqa: E731
    assert {"你好", "好"} <= {*offer("REBUILD_CONTEXT write another talk about something else, " + starter.FIRST_TOPIC)}
    assert "名字" in offer("DUPLICATE_LOCAL 你叫什么名字 is already in this talk, write a different line")
    assert not {"咖啡", "茶"} & {*offer("REBUILD_CONTEXT write another talk without 咖啡 喝茶, use only the words listed here")}
    assert not {"咖啡"} & {*offer("these lines failed: UNKNOWN_WORDS 咖啡 was never taught, use only the words listed here")}
    assert "喝" in offer("without 打包, x")
    assert "吃" in offer("without 好吃, x") and "好吃" not in offer("without 好吃, x")  # only the word itself


def test_a_talk_about_drinks_comes_back_with_hello(tool):  # noqa: F811
    first = [["你是老师吗", "Are you a teacher?"], ["我不是老师", "I'm not a teacher."], ["你是学生吗", "Are you a student?"], ["我是学生", "I'm a student."]]
    _, sent, _ = run(tool, [whole(first, DRINKS), {}], 1)
    offered = sent[1].split('"may_add":"')[1].split('"')[0].split()
    assert starter.FIRST_TOPIC in sent[1] and "你好" in offered


# 4. The mark of the writer.
@pytest.mark.parametrize("zh,en,want", [
    ("你呢？", "And you", "And you?"), ("你呢?", "And you", "And you?"), ("你呢？", "And you.", "And you?"), ("你呢", "And you", "And you?"),
    ("你叫什么？", "What is your name", "What is your name?"), ("你是老师吗？", "You are a teacher.", "You are a teacher?"),
    ("我很好。", "I'm fine", "I'm fine."), ("好的！", "Okay!", "Okay!"), ("你好！你好吗？", "Hello! Are you okay?", "Hello! How are you?"),
    ("没什么。", "It's nothing", "It's nothing."), ("他在睡觉呢。", "He is sleeping.", "He is sleeping."),
])
def test_a_question_stays_a_question(zh, en, want):
    plan = {"limit": 8, "turn_max": 8, "closed": True}
    rows = section_repair.project({"dialogs": [[zh, en]]}, ("dialogs",), {})["dialogs"]
    assert dialogue_generation.row_value(rows[0], plan)[1] == want
    assert story.polish(zh, en) == want


# 5. Only a line that is open may change its pause.
def test_a_copy_does_not_take_the_pause_away(tool):  # noqa: F811
    first = [["你好！你好吗？", "Hello! How are you?"], *MEET[1:]]
    copy = GRAMMAR | {"examples": [["你好你好吗", "Hello! How are you?"], GRAMMAR["examples"][1]]}
    data, _, _ = run(tool, [whole(first, AGAIN), copy, {"examples": [GRAMMAR["examples"][0]]}, FINE, ASK, OK], 1)
    assert data["marks"]["你好你好吗"] == "你好！你好吗"


def test_who_may_change_a_pause():
    rows = [["你好！你好吗？", "x"], ["我很好", "x"], None, None]
    s = {"marks": {"你好你好吗": "你好！你好吗", "不是我的": "不是，我的", "你好我叫安娜": "你好，我叫安娜"}, "split": True, "dialogue_ok": 0,
         "pending": {"dialogs": {"dialogs": [["不是我的", "x"]] * 4 + [["", ""]] * 4}}, "body": {"examples": [["你好我叫安娜", "x"]]},
         "candidates": {"dialog2": {"rows": [["你好你好吗", "x"], rows[1], None, None], "by": [None] * 4, "errors": {}}}}
    before = dict(s["marks"])
    punctuation.keep(s, {"dialogs": [["你好你好吗", "x"], ["不是我的", "x"], ["不，是我的", "x"], ["你好我叫安娜", "x"]]})
    assert s["marks"] == before  # the kept line, the other talk and the example
    s["candidates"]["dialog2"]["rows"][0] = None  # refused, so it is written again
    punctuation.keep(s, {"dialogs": [["你好你好吗", "x"]]})
    assert "你好你好吗" not in s["marks"]
    s = {"marks": {"我叫安娜你呢": "我叫安娜，你呢"}, "body": {"examples": [["我叫安娜你呢", "x"], ["y", "x"]]},
         "slots": {"grammar": {"examples": [None, ["y", "x"]]}}}
    punctuation.keep(s, {"examples": [["我叫安娜你呢", "x"]]})
    assert not s["marks"]  # a refused example may lose its pause


def test_the_first_of_two_equal_lines_counts():
    s = {}
    punctuation.keep(s, {"dialogs": [["你好！你好吗？", "x"], ["你好你好吗", "x"]]})
    assert s["marks"] == {"你好你好吗": "你好！你好吗"}


# 6. An answer in another shape is one failed try.
def in_shape(**dialogs):
    return {k: v for k, v in whole(MEET, AGAIN).items() if k != "dialogs"} | dialogs


@pytest.mark.parametrize("bad", [in_shape(), in_shape(dialogs="none"), in_shape(dialogs={"talk1": "x"}), in_shape(dialogs=None)])
def test_a_draft_without_talks_is_one_failed_try(tool, bad):  # noqa: F811
    data, sent, passed = run(tool, [bad, whole(MEET, AGAIN), GRAMMAR, FINE, ASK, OK], 1)
    assert passed and len(sent) == 6 and data["drafts"] == 1
    assert "two short talks" in sent[1] and '"defects":[["dialogs","' in sent[1] and "eight" in sent[1]


def test_three_drafts_without_talks_choose_the_words_first(tool):  # noqa: F811
    _, sent, _ = run(tool, [in_shape()] * 3 + [{}], 1)
    assert all("two short talks" in x for x in sent[:3]) and '"open"' in sent[3]


@pytest.mark.parametrize("shape", [
    in_shape(dialogs={"talk1": MEET, "talk2": AGAIN}), in_shape(dialogs=[MEET, AGAIN]), in_shape(**{"talk 1": MEET, "talk 2": AGAIN}),
])
def test_talks_in_another_shape_are_not_lost(tool, shape):  # noqa: F811
    data, sent, passed = run(tool, [shape, GRAMMAR, FINE, ASK, OK], 1)
    assert passed and len(sent) == 5 and data["body"]["dialogs"][2][0] == "你叫什么名字"


def test_a_short_talk_does_not_move_the_next_one():
    rows = draft.gather({"dialogs": {"a": MEET[:3], "b": AGAIN}})["dialogs"]
    assert len(rows) == 8 and rows[3] == ["", ""] and rows[4:] == AGAIN
    flat = {"dialogs": [*MEET, *AGAIN]}
    assert draft.gather(flat) is flat


# 7. The other lines of an approved lesson.
def test_a_length_edit_keeps_the_pauses_of_the_other_lines():
    lines = [["你叫什么", "x"], ["我叫王芳你呢", "I'm Wang Fang, and you?"], ["y", "x"], ["y", "x"], ["不是我的", "No, mine."], *[["y", "x"]] * 3]
    prior = {"scene": "How to Say Your Name", "words": [["你", "you"]], "dialogs": lines, "examples": [], "grammar": "g", "homework": "h"}
    marks = {"我叫王芳你呢": "我叫王芳，你呢", "不是我的": "不是，我的"}
    correction = {"prior": prior, "issue": "section overflow 4 -20", "attempt": 1}
    owners = {k: ["w"] for k in ("words", "dialogs", "grammar")}
    api = SimpleNamespace(version="v", smart=True, correction=correction | {"marks": marks}, job=SimpleNamespace(n=3, state={"previous_owners": owners}))
    s = staged.load(api, ())
    assert s["marks"] == marks and punctuation.marked("不是我的", "No, mine.", s["marks"]["不是我的"]) == "不是，我的。"
    s["marks"].clear()
    assert marks  # the request itself is not changed
    for old in ({}, {"marks": None}):  # the database before the migration, a lesson without pauses
        api.correction = correction | old
        assert staged.load(api, ())["marks"] == {}
