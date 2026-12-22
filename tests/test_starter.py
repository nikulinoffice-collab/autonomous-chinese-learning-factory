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
    {"ideas": "greeting people, asking about health, saying goodbye", "scene": "How to Greet People",
     "words": [["你好", "hi"], ["你", "you"], ["我", "I"], ["他", "he"], ["很", "very"], ["好", "good"], ["吗", "?"], ["谢谢", "thanks"]]},
    {"dialogs": [["你好", "Hello!"], ["你好你好吗", "Hello! How are you?"], ["我很好谢谢", "I'm very well, thank you."], ["谢谢你", "Thank you."]]},
    {"dialogs": [["你很好", "You are very kind."], ["谢谢他好吗", "Thanks. Is he well?"], ["他很好", "He is very well."], ["很好谢谢你", "Very good, thank you."]]},
    {"grammar": "Add this small word to the end to make a question.", "homework": "Greet two people in Mandarin",
     "examples": [["他很好吗", "Is he very well?"], ["我很好", "I am very well."]]},
]
TWO = [
    {"ideas": "names, jobs, countries", "scene": "How to Say Your Job",
     "words": [["是", "to be"], ["不", "not"], ["学生", "student"], ["老师", "teacher"], ["呢", "and"], ["也", "also"], ["她", "she"]]},
    {"dialogs": [["你是老师吗", "Are you a teacher?"], ["我是老师你呢", "I am a teacher. And you?"], ["我不是老师", "I'm not a teacher."], ["我是学生", "I'm a student."]]},
    {"dialogs": [["她是学生吗", "Is she a student?"], ["她不是学生", "She is not a student."], ["她也是老师吗", "Is she a teacher too?"], ["她是老师", "She is a teacher."]]},
    {"grammar": "Put this word before the verb to make it negative.", "homework": "Tell a friend your job",
     "examples": [["他不是学生", "He is not a student."], ["他也是老师", "He is also a teacher."]]},
]
THREE = [
    {"ideas": "drinks, food, family", "scene": "How to Talk About Drinks",
     "words": [["喝", "drink"], ["什么", "what"], ["茶", "tea"], ["水", "water"], ["咖啡", "coffee"], ["喜欢", "like"], ["要", "want"]]},
    {"dialogs": [["你喝什么", "What do you drink?"], ["我喝茶", "I drink tea."], ["你喝咖啡吗", "Do you drink coffee?"], ["我不喝咖啡", "I don't drink coffee."]]},
    {"dialogs": [["她喝什么呢", "And what does she drink?"], ["她喝水", "She drinks water."], ["老师也喝水吗", "Does the teacher drink water too?"], ["老师喜欢喝茶", "The teacher likes to drink tea."]]},
    {"grammar": "The question word stays where the answer goes.", "homework": "Ask a friend what they drink",
     "examples": [["他喝什么", "What does he drink?"], ["他要咖啡", "He wants coffee."]]},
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


def before(tool, lesson):
    history = []
    for answers in (ONE, TWO)[: lesson - 1]:
        body = {k: v for a in answers for k, v in a.items() if k != "ideas"}
        body["dialogs"] = answers[1]["dialogs"] + answers[2]["dialogs"]
        body["words"] = [[z, starter.GLOSS[z]] for z, _ in body["words"]]
        history.append(tool.record(body, history))
    return history


def run(tool, answers, lesson, calls=12):
    answers, sent = list(answers), []

    def send(path, token, body):
        sent.append(body["messages"][0]["content"])
        content = json.dumps(answers.pop(0), ensure_ascii=False)
        return 200, {"model": body["model"], "usage": {"total_tokens": 9},
                     "choices": [{"finish_reason": "stop", "message": {"content": content}}]}

    job, used, passed = tool.trial(calls, send, [f"test/{c}:free" for c in "abcdefgh"], history=before(tool, lesson))
    return job.state["work152"][0]["data"], sent, passed


def test_word_level_is_consistent():
    words = [z for z, _ in starter.POOL]
    assert len(words) == len(set(words)) > 130
    for z, gloss in starter.POOL:
        agents.reading(z)
        assert len(z) <= 4 and agents.english(gloss, 5) == gloss
    assert len({z for z, _ in starter.FACTS}) == len(starter.FACTS)
    assert all(z in words and z in text for z, text in starter.FACTS)


def test_level_grows_and_never_runs_out_of_grammar_or_words():
    history, seen = [], []
    while True:
        p = starter.extend({"kind": "learn", "limit": 8}, history)
        if "starter" not in p:
            break
        plan = p["starter"]
        assert 12 <= len(plan["open"]) <= starter.OPEN and not set(seen) & set(plan["open"])
        fresh = (plan["grammar"][:1] + [z for z in plan["open"] if z not in plan["grammar"][:1]])[:7]
        assert not starter.topic_defects(p, "How to Talk", [[z, ""] for z in fresh])
        seen += fresh
        history.append({"record": {"topic": "T", "introduced": [[z] for z in fresh], "course": {"kind": "learn", "closed": True}}})
    assert len(history) >= 18
    first = starter.extend({"kind": "learn", "limit": 8}, [])["starter"]["open"]
    assert "你好" in first and not {"块", "十", "买", "多少"} & set(first)


def test_only_a_new_course_uses_the_plan():
    assert course_engine.prepare([], {})[0]["starter"]["number"] == 1
    old = [{"record": {"course": {"kind": "learn"}}}]
    assert starter.extend({"kind": "learn", "limit": 8}, old) == {"kind": "learn", "limit": 8}


def test_factory_invents_the_topic_within_the_level(tool):
    odd = {"ideas": "x, y, z", "scene": "Who Is in Photo", "words": ONE[0]["words"][:7] + [["十块", "ten yuan"]]}
    fix = {"scene": "How to Greet People", "words": [["谢谢", "thank you"]]}
    data, sent, passed = run(tool, [odd, fix, *ONE[1:], FINE, OK], 1)
    assert passed and data["body"]["scene"] == "How to Greet People"
    assert "three different things" in sent[0] and starter.TITLE_RULE in sent[1]
    assert data["body"]["words"][0] == ["你好", "hello"]  # the checked translation


def test_a_lesson_needs_a_grammar_word():
    p = starter.extend({"kind": "learn", "limit": 8}, [])
    assert "words" in starter.topic_defects(p, "How to Greet People", [["你好", "hello"], ["谢谢", "thank you"]])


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
    assert passed and data["body"]["words"][0] == ["你好", "hello"]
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
    history = before(tool, lesson)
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
