"""The beginner plan: known words only, and every new word explained beside its sentence."""

import importlib.util
import json
from pathlib import Path

import pytest

from acl_factory import agents, art, course_engine, free_routes, lesson_v2, script_qa, starter, story
from acl_factory.curriculum import Phrase

OK = {"verdict": "PASS", "issues": []}
FINE = {"scenes": [{"happens": "Two people talk.", "bad": []}] * 2}
# Written for this test only. The factory writes its own lessons.
ONE = [
    {"scene": "Hello, How Are You"},
    {"dialogs": [["你好", "Hello!"], ["你好你好吗", "Hello! How are you?"], ["我很好谢谢", "I'm very well, thank you."], ["谢谢你", "Thank you."]]},
    {"dialogs": [["你很好", "You are very kind."], ["谢谢他好吗", "Thanks. Is he well?"], ["他很好", "He is very well."], ["很好谢谢你", "Very good, thank you."]]},
    {"grammar": "Add this small word to the end to make a question.", "homework": "Greet two people in Mandarin",
     "examples": [["他很好吗", "Is he very well?"], ["我很好", "I am very well."]]},
]
THREE = [
    {"scene": "What Do You Drink"},
    {"dialogs": [["你喝什么", "What do you drink?"], ["我喝茶", "I drink tea."], ["你喝咖啡吗", "Do you drink coffee?"], ["我不喝咖啡", "I don't drink coffee."]]},
    {"dialogs": [["她喝什么呢", "And what does she drink?"], ["她喝水", "She drinks water."], ["老师也喝水吗", "Does the teacher drink water too?"], ["老师喝茶", "The teacher drinks tea."]]},
    {"grammar": "The question word stays where the answer goes.", "homework": "Ask a friend what they drink",
     "examples": [["他喝什么", "What does he drink?"], ["他喝咖啡", "He drinks coffee."]]},
]


@pytest.fixture
def tool(monkeypatch):
    spec = importlib.util.spec_from_file_location("script_trial", Path(__file__).parents[1] / "scripts/script_trial.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    monkeypatch.setattr(free_routes, "prepare", free_routes.prepare)  # restored afterwards
    monkeypatch.setattr(art, "register", art.register)
    monkeypatch.setenv("OPENROUTER_API_KEY", "stub")
    for k in ("GROQ_API_KEY", "ZAI_API_KEY", "CLOUDFLARE_API_TOKEN"):
        monkeypatch.delenv(k, raising=False)
    return module


def run(tool, answers, lesson, calls=12):
    answers, sent = list(answers), []

    def send(path, token, body):
        sent.append(body["messages"][0]["content"])
        content = json.dumps(answers.pop(0), ensure_ascii=False)
        return 200, {"model": body["model"], "usage": {"total_tokens": 9},
                     "choices": [{"finish_reason": "stop", "message": {"content": content}}]}

    job, used, passed = tool.trial(calls, send, [f"test/{c}:free" for c in "abcdefgh"], lesson=lesson)
    return job.state["work152"][0]["data"], sent, passed


def test_plan_is_consistent():
    known = set()
    for i, (situation, longest, fact, _) in enumerate(starter.LESSONS):
        rows = starter.words(i)
        fresh = [z for z, _ in rows]
        assert 6 <= len(fresh) == len(set(fresh)) <= 8 and not known & set(fresh)
        known |= set(fresh)
        for z, gloss in rows:
            agents.reading(z)
            assert agents.english(gloss, 5) == gloss
        example = fact.rsplit(" ", 1)[-1]
        assert not starter.unknown(example, known) and len(example) <= longest <= 8
        assert situation.isascii()


def test_only_a_new_course_uses_the_plan():
    assert course_engine.prepare([], {})[0]["starter"]["situation"].startswith("saying hello")
    old = [{"record": {"course": {"kind": "learn"}}}]
    assert starter.extend({"kind": "learn", "limit": 8}, old) == {"kind": "learn", "limit": 8}


def test_unknown_words():
    known = {"你", "好", "吗", "咖啡", "要"}
    assert starter.unknown("你要咖啡吗", known) == ""
    assert starter.unknown("请帮我打包", known) == "请帮我打包"
    assert starter.unknown("你要咖吗", known) == "咖"
    p = {"closed": True, "turn_max": 4}
    assert starter.defect("你要咖啡吗", p, known).startswith("TOO_LONG")
    assert starter.defect("我要咖啡", p, known).startswith("UNKNOWN_WORDS 我")
    assert starter.defect("我要咖啡", {}, known) is None


def test_first_lesson_end_to_end(tool):
    data, sent, passed = run(tool, [*ONE, FINE, OK], 1)
    assert passed and data["body"]["words"] == starter.words(0)
    assert "ONLY vocab and known" in sent[1] and "Talks:" in sent[4]
    assert "Independent Mandarin audit" in sent[5]


def test_later_lesson_uses_earlier_words(tool):
    data, sent, passed = run(tool, [*THREE, FINE, OK], 3)
    assert passed and '"老师"' in sent[1]


def test_unknown_word_goes_back_to_the_writer(tool):
    bad = {"dialogs": [*ONE[1]["dialogs"][:3], ["请帮我打包", "Please pack it."]]}
    fix = {"dialogs": [ONE[1]["dialogs"][3]]}
    data, sent, passed = run(tool, [ONE[0], bad, fix, *ONE[2:], FINE, OK], 1)
    assert passed and "UNKNOWN_WORDS" in sent[2] and "打包" not in str(data["body"])


def test_talk_check_reopens_only_the_bad_turn(tool):
    fail = {"scenes": [{"happens": "Greeting.", "bad": []}, {"happens": "Odd reply.", "bad": [4]}]}
    new = ["他很好谢谢你", "He is very well, thank you."]
    data, sent, passed = run(tool, [*ONE, fail, {"dialogs": [new]}, FINE, OK], 1)
    assert passed and data["body"]["dialogs"][:7] == ONE[1]["dialogs"] + ONE[2]["dialogs"][:3]
    assert data["body"]["dialogs"][7] == new


def unit(tool, answers, lesson):
    data, _, passed = run(tool, [*answers, FINE, OK], lesson)
    assert passed
    history = tool.past(lesson)
    from acl_factory import memory
    plan, review = course_engine.prepare(history, memory.index(history))
    return agents.parse(json.dumps(data["body"]), review, plan | {"policy": 152})


@pytest.mark.parametrize("answers,lesson", [(ONE, 1), (THREE, 3)])
def test_every_new_word_is_explained_then_heard_in_a_sentence(tool, answers, lesson):
    u = unit(tool, answers, lesson)
    block = lesson_v2.lesson_script(lesson, u)[3]
    explained, heard = set(), set()
    for line in block:
        if line.style == "context":
            assert explained - heard and any(w in line.text for w in explained - heard)
            heard = set(explained)
        elif line.phrase:
            explained.add(line.text)
    assert explained == heard == {w.hanzi for w in u.words}


def test_audit_rejects_a_word_without_its_sentence(tool):
    u = unit(tool, ONE, 1)
    blocks = lesson_v2.lesson_script(1, u)
    blocks[3] = [x for x in blocks[3] if x.style != "context"]
    with pytest.raises(ValueError, match="word without its sentence"):
        script_qa.audit(1, blocks, u)


def test_a_word_nobody_uses_is_refused():
    a, b = Phrase("茶", "chá", "tea"), Phrase("水", "shuǐ", "water")
    with pytest.raises(ValueError, match="unused word"):
        starter.groups([a, b], [Phrase("我喝茶", "wǒ hē chá", "I drink tea")])


def test_simple_greeting_is_allowed_for_beginners_only():
    rows = ONE[1]["dialogs"]
    assert story.scene(rows, story.MIN_FIRST) == {}
    short = [["你好", "Hello!"], ["你好吗", "How are you?"], ["我很好", "I'm fine."], ["谢谢", "Thanks."]]
    assert story.scene(short, story.MIN_FIRST) == {} and "scene" in story.scene(short)
