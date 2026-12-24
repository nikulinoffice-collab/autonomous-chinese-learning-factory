"""The beginner plan: known words only, and every new word explained beside its sentence."""

import importlib.util
import json
from pathlib import Path

import pytest

from acl_factory import agents, art, course_engine, free_routes, lesson_v2, script_qa, section_repair, starter, story
from acl_factory.curriculum import Phrase

pytestmark = pytest.mark.usefixtures("anygoal", "wordsfirst")

OK = {"verdict": "PASS", "issues": []}
FINE = {"early": False, "scenes": [{"happens": "Two people talk.", "bad": []}] * 2}
# Written for this test only. The factory writes its own lessons.
ONE = [
    {"ideas": "greeting people, asking about health, saying goodbye", "scene": "How to Greet People",
     "words": [["你好", "hi"], ["你", "you"], ["我", "I"], ["他", "he"], ["很", "very"], ["好", "good"], ["吗", "?"], ["谢谢", "thanks"]]},
    {"dialogs": [["你好", "Hello!"], ["你好你好吗", "Hello! How are you?"], ["我很好谢谢", "I'm very well, thank you."], ["谢谢你", "Thank you."]]},
    {"dialogs": [["你很好", "You are very kind."], ["谢谢他好吗", "Thanks. Is he well?"], ["他很好", "He is very well."], ["很好谢谢你", "Very good, thank you."]]},
    {"point": "很", "broken": "很他好吗", "grammar": "Put 很 between the person and the adjective.", "homework": "Greet two people in Mandarin",
     "examples": [["他很好吗", "Is he very well?"], ["我很好", "I am very well."]]},
]
TWO = [
    {"ideas": "names, jobs, countries", "scene": "How to Say Your Job",
     "words": [["是", "to be"], ["不", "not"], ["学生", "student"], ["老师", "teacher"], ["呢", "and"], ["也", "also"], ["她", "she"]]},
    {"dialogs": [["你是老师吗", "Are you a teacher?"], ["我是老师你呢", "I am a teacher. And you?"], ["我不是老师", "I'm not a teacher."], ["我是学生", "I'm a student."]]},
    {"dialogs": [["她是学生吗", "Is she a student?"], ["她不是学生", "She is not a student."], ["她也是老师吗", "Is she a teacher too?"], ["她是老师", "She is a teacher."]]},
    {"grammar": "Put 不 before the verb to make it negative.", "homework": "Tell a friend your job",
     "examples": [["他不是学生", "He is not a student."], ["他也是老师", "He is also a teacher."]]},
]
THREE = [
    {"ideas": "drinks, food, family", "scene": "How to Talk About Drinks",
     "words": [["喝", "drink"], ["什么", "what"], ["茶", "tea"], ["水", "water"], ["咖啡", "coffee"], ["喜欢", "like"], ["要", "want"]]},
    {"dialogs": [["你喝什么", "What do you drink?"], ["我喝茶", "I drink tea."], ["你喝咖啡吗", "Do you drink coffee?"], ["我不要咖啡", "I don't want coffee."]]},
    {"dialogs": [["她喝什么呢", "And what does she drink?"], ["她喝水", "She drinks water."], ["老师也喝水吗", "Does the teacher drink water too?"], ["老师喜欢喝茶", "The teacher likes to drink tea."]]},
    {"point": "喝", "broken": "他咖啡喝", "grammar": "喝 always comes before the thing you drink.", "homework": "Ask a friend what they drink",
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


def BLIND(text, broken=None, true=True):
    """The checking model finds the odd sentence among the shuffled ones."""
    rows = json.loads(text.split("Sentences ")[1].split(" Rule about ")[0])
    bad = broken or ("很他好吗", "他咖啡喝", "我去旅游周末")
    return {"wrong": [int(k) for k, z in rows.items() if z in bad], "rule_true": true}


def reply(answers, text):
    answer = answers.pop(0)
    return json.dumps(answer(text) if callable(answer) else answer, ensure_ascii=False)


def shown(text):
    """The known words a request names."""
    return json.JSONDecoder().raw_decode(text.split('"known":')[1])[0].split()


def before(tool, lesson):
    history = []
    for answers in (ONE, TWO)[: lesson - 1]:
        body = {k: v for a in answers for k, v in a.items() if k in ("scene", "words", "grammar", "examples", "homework")}
        body["dialogs"] = answers[1]["dialogs"] + answers[2]["dialogs"]
        body["words"] = [[z, starter.GLOSS[z]] for z, _ in body["words"]]
        history.append(tool.record(body, history))
    return history


def run(tool, answers, lesson, calls=12):
    answers, sent = list(answers), []

    def send(path, token, body):
        sent.append(body["messages"][0]["content"])
        content = reply(answers, sent[-1])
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
        plan = p["starter"]
        if not plan["open"]:
            break
        assert 12 <= len(plan["open"]) <= starter.OPEN and not set(seen) & set(plan["open"])
        fresh = (plan["grammar"][:1] + [z for z in plan["open"] if z not in plan["grammar"][:1]])[:7]
        fresh = [z for z, _ in starter.complete(plan, [[z, ""] for z in fresh], seen)]
        assert not starter.topic_defects(p, "How to Talk", [[z, ""] for z in fresh], known=seen)
        seen += fresh
        history.append({"record": {"topic": "T", "introduced": [[z] for z in fresh], "course": {"kind": "learn", "closed": True}}})
    assert len(history) >= 18
    first = starter.extend({"kind": "learn", "limit": 8}, [])["starter"]["open"]
    assert "你好" in first and not {"块", "十", "买", "多少"} & set(first)


def test_only_a_new_course_uses_the_plan():
    assert course_engine.prepare([], {})[0]["starter"]["number"] == 1
    old = [{"record": {"course": {"kind": "learn"}}}]
    assert starter.extend({"kind": "learn", "limit": 8}, old) == {"kind": "learn", "limit": 8}


def test_factory_invents_the_topic_within_the_level(tool, onedraft):
    odd = {"ideas": "x, y, z", "scene": "Who Is in Photo", "words": ONE[0]["words"][:7] + [["十块", "ten yuan"]]}
    fix = {"scene": "How to Greet People", "words": [["谢谢", "thank you"]]}
    data, sent, passed = run(tool, [odd, odd, fix, *ONE[1:], FINE, BLIND, OK], 1)
    assert passed and data["body"]["scene"] == "How to Greet People"
    assert starter.FIRST_TOPIC in sent[1] and all(starter.TITLE_RULE in x for x in sent[:3])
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
    data, sent, passed = run(tool, [*ONE, FINE, BLIND, OK], 1)
    assert passed and data["body"]["words"][0] == ["你好", "hello"]
    assert "the two names only, any other word is refused" in sent[1] and "Talks:" in sent[4]
    assert "strict Mandarin teacher" in sent[5] and "on purpose" not in sent[5]
    assert "Independent Mandarin audit" in sent[6]


def test_later_lesson_uses_earlier_words(tool):
    data, sent, passed = run(tool, [*THREE, FINE, BLIND, OK], 3)
    assert passed and "老师" in shown(sent[1])


def test_unknown_word_goes_back_to_the_writer(tool):
    bad = {"dialogs": [*ONE[1]["dialogs"][:3], ["请帮我打包", "Please pack it."]]}
    fix = {"dialogs": [ONE[1]["dialogs"][3]]}
    data, sent, passed = run(tool, [ONE[0], bad, fix, *ONE[2:], FINE, BLIND, OK], 1)
    assert passed and "UNKNOWN_WORDS" in sent[2] and "打包" not in str(data["body"])


def test_talk_check_reopens_only_the_bad_turn(tool):
    fail = {"scenes": [{"happens": "Greeting.", "bad": []}, {"happens": "Odd reply.", "bad": [4]}]}
    new = ["他很好谢谢你", "He is very well, thank you."]
    data, sent, passed = run(tool, [*ONE, fail, {"dialogs": [new]}, FINE, BLIND, OK], 1)
    assert passed and data["body"]["dialogs"][:7] == ONE[1]["dialogs"] + ONE[2]["dialogs"][:3]
    assert data["body"]["dialogs"][7] == new


def unit(tool, answers, lesson):
    data, _, passed = run(tool, [*answers, FINE, BLIND, OK], lesson)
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


ALONE = [
    {"ideas": "trips, weather, health", "scene": "Planning a Weekend Trip",
     "words": [["火车", "train"], ["飞机", "plane"], ["票", "ticket"], ["周末", "weekend"], ["一起", "together"], ["旅游", "travel"], ["酒店", "hotel"]]},
    {"dialogs": [["周末你想去哪里", "Where do you want to go this weekend?"], ["我想去北京旅游", "I want to travel to Beijing."],
                 ["我们一起去吗", "Shall we go together?"], ["好我去买火车票", "Sure, I'll buy the train tickets."]]},
    {"dialogs": [["你买火车票了吗", "Did you buy the train tickets?"], ["没有票了", "There are no tickets left."],
                 ["坐飞机去好吗", "Shall we go by plane?"], ["好我喜欢坐飞机", "Sure, I like flying."]]},
    {"point": "周末", "broken": "我去旅游周末", "grammar": "Put 周末 before the verb in Mandarin.", "homework": "Plan a weekend trip with a friend",
     "examples": [["我周末去旅游", "I travel on the weekend."], ["他周末住酒店", "He stays at a hotel on the weekend."]]},
]


def test_factory_continues_alone_after_the_word_list(tool, onedraft, nomap):
    from acl_factory import memory

    history = []
    while True:
        plan, review = course_engine.prepare(history, memory.index(history))
        fresh = []
        if plan["kind"] == "learn":
            if not plan["starter"]["open"]:
                break
            first = plan["starter"]["grammar"][:1]
            fresh = (first + [z for z in plan["starter"]["open"] if z not in first])[:7]
        history.append({"record": {
            "introduced": [[z, agents.reading(z), starter.GLOSS[z]] for z in fresh], "review": [r.hanzi for r in review],
            "active": fresh or plan["focus"], "topic": f"Topic {len(history)}",
            "course": plan | {"grammar": f"Rule number {len(history)}", "reviewed": True}}})
    answers, sent = [ALONE[0], *ALONE, FINE, BLIND, OK], []

    def send(path, token, body):
        sent.append(body["messages"][0]["content"])
        return 200, {"model": body["model"], "usage": {"total_tokens": 9}, "choices": [
            {"finish_reason": "stop", "message": {"content": reply(answers, sent[-1])}}]}

    job, _, passed = tool.trial(12, send, [f"test/{c}:free" for c in "abcdefgh"], history=history)
    assert passed and job.state["work152"][0]["data"]["body"]["scene"] == "Planning a Weekend Trip"
    assert max(len(t.encode()) for t in sent[:5]) <= 3744 - 650  # leaves 650 tokens for the answer
    assert "6 to 8 in all" in sent[0] and "three small next steps" in sent[0]
    # Basic words stay visible to the writer however long the course is.
    assert {"你", "我", "吗", "北京", "谁", "有", "没有", "的", "朋友"} <= set(shown(sent[2]))
    assert "earlier_rules" in sent[4] and "Rule number" in sent[4]


def test_false_rule_is_replaced(tool):
    """The checker accepts the "broken" sentence, so the rule proved nothing."""
    second = {"point": "好", "broken": "他好很吗", "grammar": "好 comes last in a simple statement.",
              "examples": ONE[3]["examples"]}
    fixed = lambda text: BLIND(text, ("他好很吗",))  # noqa: E731
    data, sent, passed = run(tool, [*ONE, FINE, lambda text: BLIND(text, ("none",)), second, fixed, OK], 1)
    assert passed and data["body"]["grammar"] == second["grammar"] and data["rule_fails"] == 1
    assert sum("Talks:" in x for x in sent) == 1  # good dialogues are not checked twice


def test_untrue_rule_with_the_right_sentence_is_rejected(tool):
    data, _, passed = run(tool, [*ONE, FINE, lambda text: BLIND(text, true=False)], 1, calls=6)
    assert not passed and data["rule_fails"] == 1 and "rule" not in data


def test_prepared_fact_is_used_after_three_failures(tool):
    bad = dict(ONE[3], broken="我喝茶")
    again = {"point": "很", "broken": "我喝茶", "grammar": ONE[3]["grammar"]}
    # The writer even tries its own rule once more. Only the examples are asked for.
    fact = {"examples": [["他好吗", "Is he well?"], ["你很好吗", "Are you very well?"]]}
    data, sent, passed = run(tool, [*ONE[:3], bad, again, again, fact, FINE, OK], 1)
    assert passed and data["rule_fails"] == 3 and starter.FACTS[0][1] in sent[6]
    assert data["body"]["grammar"] == starter.FACTS[0][1]
    assert not any("strict Mandarin teacher" in x for x in sent)


def test_what_counts_as_a_broken_example():
    from acl_factory import grammar_lab

    assert grammar_lab.variant("很他好吗", "他很好吗") and grammar_lab.variant("他是好", "他很好")
    assert grammar_lab.variant("我有不茶", "我没有茶")
    assert not grammar_lab.variant("他很好", "他很好") and not grammar_lab.variant("我喝茶", "他很好吗")


def test_rule_already_taught(tool):
    from types import SimpleNamespace

    from acl_factory import grammar_lab

    api = SimpleNamespace(history={}, course_plan={"turn_max": 6},
                          verified=[{"record": {"course": {"grammar": "Put 很 between a person and an adjective."}}}])
    s = {"body": {"words": ONE[0]["words"]}}
    assert "already taught" in grammar_lab.problem(ONE[3], ONE[3]["grammar"], ONE[3]["examples"], s, api)
    api.verified = []
    assert grammar_lab.problem(ONE[3], ONE[3]["grammar"], ONE[3]["examples"], s, api) is None


def test_false_rule_never_replaces_the_prepared_one(tool):
    """After three refusals the text is pinned, whatever the writer sends."""
    bad = dict(ONE[3], broken="我喝茶")
    again = {"point": "很", "broken": "我喝茶", "grammar": ONE[3]["grammar"]}
    lie = {"grammar": "吗 always comes before the verb.", "examples": [["他好吗", "Is he well?"], ["你很好吗", "Are you very well?"]]}
    data, _, passed = run(tool, [*ONE[:3], bad, again, again, lie, FINE, OK], 1)
    assert passed and data["body"]["grammar"] == starter.FACTS[0][1]


def test_examples_must_use_the_word_of_the_rule(tool):
    bad = dict(ONE[3], broken="我喝茶")
    again = {"point": "很", "broken": "我喝茶", "grammar": ONE[3]["grammar"]}
    off = {"examples": [["他好", "He is well."], ["谢谢他", "Thank him."]]}
    fix = {"examples": [["他好吗", "Is he well?"]]}
    data, sent, passed = run(tool, [*ONE[:3], bad, again, again, off, fix, FINE, OK], 1)
    assert passed and "the rule is about it" in sent[7]


def test_refused_fact_is_not_offered_again():

    text = starter.FACTS[0][1]
    s = {"body": {"grammar": text, "examples": [["他好吗", "a"], ["你好吗", "b"]], "homework": "x"}, "owners": {}}
    section_repair.reopen(s, "grammar", [["grammar", None, "P1", "grammar"]])
    plan = {"starter": {"number": 1}}
    assert s["refused_facts"] == [text]
    assert starter.fact(plan, [["吗", "?"], ["很", "very"]], refused=[text]) == starter.FACTS[1][1]
    assert starter.fact(plan, [["吗", "?"], ["很", "very"]], taught=[text]) == starter.FACTS[1][1]


def test_prepared_rules_can_be_taught_word_for_word():
    for z, text in starter.FACTS:
        assert agents.scalar("grammar", text, 14) == text and agents.rule_word(text) == z
        assert agents.HANZI.search(agents.spoken_rule(text)) is None


def test_rule_word_is_said_in_chinese(tool):
    """The English voice read hen as a bird."""
    unit = tool_unit(tool, ONE)
    block = lesson_v2.lesson_script(1, unit)[5]
    assert [x.text for x in block[:3]] == ["Listen to this word.", "很", "Put this word between the person and the adjective."]
    assert block[1].phrase.pinyin == "hěn" and block[2].phrase is None
    script_qa.audit(1, lesson_v2.lesson_script(1, unit), unit)


def tool_unit(tool, answers):
    data, _, passed = run(tool, [*answers, FINE, BLIND, OK], 1)
    assert passed
    plan, review = course_engine.prepare([], {})
    plan["policy"] = 152
    return agents.parse(json.dumps(data["body"]), review, plan)


def test_rule_text_limits():
    assert agents.spoken_rule("The word 很 goes first.") == "This word goes first."
    for text in ("Put 很 before 好 in a sentence.", "Put 很 (hen) before the adjective."):
        with pytest.raises(ValueError):
            agents.scalar("grammar", text, 14)
    with pytest.raises(ValueError):
        agents.scalar("homework", "Say 很 three times", 9)
    assert not course_engine.same_word("很 goes first", "也 goes first")


def test_rule_never_carries_pinyin():
    for text in ("很 or hen goes before the adjective.", "Put 吗, ma, at the end.", "有 or you means have.", "什么 or shenme stays last."):
        with pytest.raises(ValueError, match="never in pinyin"):
            agents.scalar("grammar", text, 14)
    for text in ("有 goes between you and the thing.", "喝 goes before the drink he wants.", "什么 stays last, let me see."):
        assert agents.scalar("grammar", text, 14) == text


def test_character_inside_another_word_is_not_an_example():
    known = {"对不起", "我", "很", "忙", "不"}
    assert not starter.uses("不", "对不起我很忙", known) and starter.uses("不", "对不起我不忙", known)
    assert not starter.uses("在", "我现在很忙", known) and starter.uses("吗", "你好吗", known)


NO = {"verdict": "FAIL", "issues": [["grammar", None, "P1", "grammar"]]}
BAD = [dict(ONE[3], broken="我喝茶"), *[{"point": "很", "broken": "我喝茶", "grammar": ONE[3]["grammar"]}] * 2]
MA = {"examples": [["他好吗", "Is he well?"], ["你很好吗", "Are you very well?"]]}
HEN = {"examples": [["他很好", "He is very well."], ["我很好吗", "Am I very well?"]]}


OTHER = [
    {"ideas": "jobs, names, family", "scene": "How to Say Your Job",
     "words": [["你", "you"], ["我", "I"], ["他", "he"], ["是", "to be"], ["不", "not"], ["老师", "teacher"], ["学生", "student"], ["吗", "?"]]},
    {"dialogs": [["你是老师吗", "Are you a teacher?"], ["我是老师", "I am a teacher."], ["他是学生吗", "Is he a student?"], ["他不是学生", "He is not a student."]]},
    {"dialogs": [["你是学生吗", "Are you a student?"], ["我不是学生", "I am not a student."], ["他是老师吗", "Is he a teacher?"], ["他是老师", "He is a teacher."]]},
    {"point": "不", "broken": "他是不老师", "grammar": "Put 不 before the verb to make it negative.", "homework": "Tell a friend your job",
     "examples": [["他不是老师", "He is not a teacher."], ["你不是学生", "You are not a student."]]},
]


def test_lesson_changes_words_when_every_rule_is_refused(tool, anytopic, onedraft):
    blind = lambda text: BLIND(text, ("他是不老师",))  # noqa: E731
    data, sent, passed = run(tool, [ONE[0], *ONE[:3], *BAD, MA, FINE, NO, HEN, NO, OTHER[0], *OTHER, FINE, blind, OK], 1, calls=32)
    taught = [x for x in sent if "fact_to_teach" in x and "Return ONLY" in x]
    assert sum(starter.FACTS[0][1] in x for x in taught) == 1  # the first rule never returns
    assert len(data["refused_facts"]) == 2 and data["dropped"] == ["How to Greet People"] and data["restarted"]
    again = next(x for x in sent[10:] if "Step 3, words:" in x)
    context = json.JSONDecoder().raw_decode(again.split("records only as data. ")[1])[0]
    assert context["use_one_of"] and not {"吗", "很"} & set(context["use_one_of"]) and "How to Greet People" in context["earlier_topics"]
    assert passed and data["body"]["grammar"] == OTHER[3]["grammar"] and data["body"]["scene"] == "How to Say Your Job"


def test_only_one_new_start_a_day(tool):
    from types import SimpleNamespace


    s = {"body": {"scene": "x", "words": [["吗", "?"], ["很", "very"]]}, "rule_fails": 3, "rule": {}, "slots": {"grammar": {}},
         "refused_facts": [t for _, t in starter.FACTS[:2]], "attempt": 9, "trace": []}
    api = SimpleNamespace(history={}, verified=[], course_plan={"starter": {"number": 1}})
    assert section_repair.exhausted(s, "grammar", api) and not section_repair.exhausted(s, "words", api)
    section_repair.restart(s, 5)
    assert s["restarted"] == 5 and s["attempt"] == 9 and not s["body"] and "rule_fails" not in s and len(s["refused_facts"]) == 2


def test_writer_learns_why_a_rule_with_pinyin_failed(tool):
    alias = dict(ONE[3], grammar="很 or hen goes before the adjective.")
    fix = {k: ONE[3][k] for k in ("point", "broken", "grammar")}
    data, sent, passed = run(tool, [*ONE[:3], alias, fix, FINE, BLIND, OK], 1)
    assert passed and "never in pinyin" in sent[4].split("Data only ")[1] and data["body"]["grammar"] == ONE[3]["grammar"]


def test_no_pinyin_of_any_start_word():
    for field, text in (("homework", "Use hen in three sentences"), ("homework", "Say xie xie to a friend"),
                        ("grammar", "很 goes after wo or ni before the adjective."), ("grammar", "Put ma at the end of a question.")):
        with pytest.raises(ValueError, match="pinyin"):
            agents.scalar(field, text, 14)
    for text in ("Say ni hao to two people", "Tell a friend you live in Beijing", "Ask what he can do", "Sing a song to your mama"):
        assert agents.scalar("homework", text, 9) == text


def test_writer_learns_why_homework_with_pinyin_failed(tool):
    bad = dict(ONE[3], homework="Use hen in three sentences")
    data, sent, passed = run(tool, [*ONE[:3], bad, {"homework": ONE[3]["homework"]}, FINE, BLIND, OK], 1)
    assert passed and data["body"]["homework"] == ONE[3]["homework"] and len(sent) == 8


TWO_RULE = {**TWO[3], "point": "不", "broken": "他学生不是", "grammar": "Put 不 before the verb to make it negative.",
            "examples": [["他不是学生", "He is not a student."], ["你不是老师", "You are not a teacher."]]}
ODD = lambda text: BLIND(text, ("他学生不是",))  # noqa: E731


def test_a_line_nobody_can_read_for_sure_is_replaced_at_once():
    """No model is asked: in a trial the best one repeated the mistakes of the dictionary."""
    from acl_factory import dialogue_generation, readings, staged

    # A new word: 朝阳 is zhāo yáng or cháo yáng. In a course without the beginner plan nothing changes.
    words = {"words": [["朝阳", "morning sun"], *([z, "x"] for z in ("银行", "蓝色", "地铁", "冬天", "春天"))]}
    p = {"limit": 8, "focus": [], "closed": True}
    assert staged.normalize(words, p, (), {})[1] == {"words[0]": readings.UNCLEAR % "朝"}
    assert staged.normalize(words, {**p, "closed": False}, (), {})[1] == {}
    # Words that are repeated were accepted long ago.
    again = {**p, "focus": [z for z, _ in words["words"]], "meanings": dict(words["words"])}
    assert staged.normalize(words, again, (), {})[1] == {}
    # A turn: 谁家 may be shuí jiā or shéi jiā.
    s, api = scene_state()
    s["body"]["words"] += [["谁", "who"], ["家", "home"]]
    rows = [["你好", "Hello."], ["谁家", "Whose home?"], ["我叫李明", "I'm Li Ming."], ["你叫什么", "What's your name?"]]
    dialogue_generation.accept({"dialogs": rows}, s, api, (), None, "m")
    assert s["candidates"]["dialog1"]["errors"] == {"2": readings.UNCLEAR % "谁"}


def test_words_the_learner_knows_are_read_as_taught():
    from acl_factory import readings

    pool = [z for z, _ in starter.POOL]
    # The dictionary word 说中 inside 说中文 made this everyday line doubtful.
    for z in ("你会说中文吗", "你是好学生吗", "我在学校都很忙", *pool):
        assert not readings.unclear(z)
    # A word of a later lesson counts too. The sentence around it does not change its sound.
    assert readings.unclear("我还没吃") and not readings.unclear("银行", ("银行",))
    known = ("飞快", "跑", "跳", "音量", "头发", "把", "小", "请", "只", "得", "书", "街")
    # The words around them decide: how well, must, the counting word.
    for z, sound in (("他飞快地跑", "de"), ("他高兴得跳", "de"), ("老师得工作", "děi"), ("头发很长", "cháng"), ("两只猫", "zhī")):
        assert not readings.unclear(z, known) and sound in agents.reading(z).split()
    for z in ("他调到这里", "他走过这条街", "我还朋友"):
        assert readings.unclear(z, (*known, "调"))
    # The dictionary says diào, and nobody noticed. What stands after it decides.
    assert "tiáo" in agents.reading("请把音量调小").split() and not readings.unclear("请把音量调小", (*known, "调"))
    # The card of a new word shows one reading, so its lines cannot use the other one.
    assert readings.unclear("两只猫", known, ("只",)) == "只" and not readings.unclear("我只喝茶", known, ("只",))


def refuse_homework(text):
    refuse_homework.n += 1
    if "Talks:" in text:
        return FINE
    if "strict Mandarin teacher" in text:
        return BLIND(text)
    if "Independent Mandarin audit" in text:
        return {"verdict": "FAIL", "issues": [["homework", None, "P1", "meaning"]]}
    return {"homework": ["Greet two people today", "Say hello to two friends", "Ask two friends about their day"][refuse_homework.n % 3]}


def test_stubborn_reviewer_does_not_burn_the_whole_day(tool, onedraft):

    refuse_homework.n = 0
    data, sent, passed = run(tool, [ONE[0], *ONE, *[refuse_homework] * 13, ONE[0], *ONE, *[refuse_homework] * 60], 1, calls=80)
    assert not passed and sum("Step 3, words:" in x for x in sent) == 2  # one new start
    assert data["turned"]["grammar"] == section_repair.REFUSALS and data["wait_reason"] == "circles"
    assert len(sent) < 40


def test_circle_limits():
    from types import SimpleNamespace

    from acl_factory import section_repair as r

    api = SimpleNamespace(course_plan={"closed": True})
    assert not r.stuck({}, api) and not r.stuck({"turned": {"dialogs": 5}, "spent": 35}, api)
    assert r.stuck({"rebuilt": r.REBUILT}, api) and not r.stuck({"rebuilt": r.REBUILT - 1}, api)
    assert r.stuck({"turned": {"dialogs": 6}}, api) and r.stuck({"spent": 36}, api)
    api.correction = {"attempt": 1}
    assert r.stuck({"spent": 99}, api)
    api.course_plan = {}  # courses that began before the beginner plan
    assert not r.stuck({"spent": 99}, api)


def test_new_start_drops_every_old_line():
    from acl_factory import section_repair as r

    s = {"body": {"scene": "x"}, "slots": 1, "candidates": 1, "row_authors": 1, "contributors": 1, "checked": 1, "rule": 1,
         "dialogue_ok": 0, "review165": 1, "turned": {"dialogs": 6}, "spent": 40, "rebuilt": 3, "trace": []}
    r.restart(s, 9)
    assert not {"slots", "candidates", "row_authors", "contributors", "checked", "rule", "dialogue_ok", "review165", "rebuilt"} & set(s)
    assert s["turned"] == {} and s["spent"] == 0


def test_review_lesson_has_a_limit_too(tool, nomap):
    """Lessons 6 and 7 of a week repeat old words, so only the text can change."""
    from acl_factory import memory

    history = []
    while True:
        plan, review = course_engine.prepare(history, memory.index(history))
        if plan["kind"] != "learn":
            break
        first = plan["starter"]["grammar"][:1]
        fresh = (first + [z for z in plan["starter"]["open"] if z not in first])[:7]
        history.append({"record": {
            "introduced": [[z, agents.reading(z), starter.GLOSS[z]] for z in fresh], "review": [r.hanzi for r in review],
            "active": fresh, "topic": f"Topic {len(history)}",
            "course": plan | {"grammar": f"Rule number {len(history)}", "reviewed": True}}})
    assert len(history) == 5 and "starter" not in plan
    words = {"scene": "How to Order Coffee", "words": [[z, g] for z, g in plan["meanings"].items()]}
    one = {"dialogs": [["你们是哪里人", "Where are you from?"], ["我是中国人", "I'm Chinese."],
                       ["他也是中国人吗", "Is he Chinese too?"], ["他是美国人", "He's American."]]}
    two = {"dialogs": [["你们喝什么", "What are you drinking?"], ["我们喝茶谢谢", "We're having tea, thanks."],
                       ["你们很忙吗", "Are you very busy?"], ["我们不忙", "We're not busy."]]}
    sent, tasks = [], iter(range(99))

    def send(path, token, body):
        text = body["messages"][0]["content"]
        sent.append(text)
        if "Independent Mandarin audit" in text:
            answer = {"verdict": "FAIL", "issues": [["homework", None, "P1", "meaning"]]}
        elif "Talks:" in text:
            answer = FINE
        elif "Write one short talk" in text:
            answer = two if '"earlier"' in text else one
        elif '"required"' in text:
            answer = words
        else:
            answer = {"homework": ["Greet two people", "Say hello to two friends", "Ask two friends about lunch"][next(tasks) % 3]}
            if '"examples"' in text.split("Data only")[0]:
                answer |= {"grammar": "The person comes before the verb.",
                           "examples": [["不客气我很高兴", "You're welcome. I'm very happy."], ["他吃什么", "What does he eat?"]]}
        return 200, {"model": body["model"], "usage": {"total_tokens": 9}, "choices": [
            {"finish_reason": "stop", "message": {"content": json.dumps(answer, ensure_ascii=False)}}]}

    job, used, passed = tool.trial(80, send, [f"test/{c}:free" for c in "abcdefgh"], history=history)
    data = job.state["work152"][0]["data"]
    assert not passed and data["wait_reason"] == "circles" and data["turned"]["grammar"] == 6
    assert used < 40 and sum('"required"' in x for x in sent) == 2


def test_length_edit_stops_for_the_day_and_keeps_the_lesson(tool, monkeypatch):
    prior = {k: v for a in ONE for k, v in a.items() if k in ("scene", "words", "grammar", "examples", "homework")}
    prior["dialogs"] = ONE[1]["dialogs"] + ONE[2]["dialogs"]
    prior["words"] = [[z, starter.GLOSS[z]] for z, _ in prior["words"]]
    correction = {"prior": prior, "issue": "section overflow 7 -12", "attempt": 1}
    owners = {k: ["writer"] for k in ("words", "dialogs", "grammar")}

    class Budget(tool.gateway.Budget):
        correction = property(lambda self: correction, lambda self, value: None)

    class Job(tool.Job):
        def __init__(self):
            super().__init__()
            self.state["previous_owners"] = owners

    monkeypatch.setattr(tool.gateway, "Budget", Budget)
    monkeypatch.setattr(tool, "Job", Job)
    lines, count, waits = ["他好", "他很好你好", "你好他好", "我很好你好吗"], iter(range(99)), []

    def send(path, token, body):
        text = body["messages"][0]["content"]
        if "Talks:" in text:
            answer = {"scenes": [{"happens": "a", "bad": []}, {"happens": "b", "bad": [1]}]}
        else:
            answer = {"dialogs": [[lines[next(count) % len(lines)], "He is well."]]}
        return 200, {"model": body["model"], "usage": {"total_tokens": 9}, "choices": [
            {"finish_reason": "stop", "message": {"content": json.dumps(answer, ensure_ascii=False)}}]}

    save = tool.Job.call

    def call(self, op, number, value, event):
        if value["data"].get("wait_reason") == "circles":
            waits.append(value["data"]["retry_at"])
        return save(self, op, number, value, event)

    monkeypatch.setattr(tool.Job, "call", call)
    job, used, passed = tool.trial(30, send, [f"test/{c}:free" for c in "abcdefgh"])
    data = job.state["work152"][0]["data"]
    assert not passed and waits and waits[0] % 86400 == 0
    assert data["body"]["words"] == prior["words"] and data["body"]["scene"] == prior["scene"] and "restarted" not in data


def test_refused_rules_do_not_count_as_circles(tool):
    """Three invented and two prepared rules may fail. That is normal work, not a circle."""
    data, sent, _ = run(tool, [*ONE, FINE, lambda text: BLIND(text, true=False)], 1, calls=6)
    assert data["rule_fails"] == 1 and "turned" not in data


def test_useful_answers_are_counted(tool):
    data, sent, passed = run(tool, [*ONE, FINE, BLIND, OK], 1)
    assert passed and data["spent"] == len(sent) - 1 == 6  # the final approval ends the lesson


def test_pinyin_in_a_title_and_english_names():
    with pytest.raises(ValueError, match="pinyin"):
        agents.scalar("scene", "How to Use Hen", 5)
    for field, text in (("scene", "How to Say Ni Hao"), ("homework", "Count ten yuan"), ("homework", "Invite a friend to tai chi"),
                        ("homework", "Play ping pong with a friend")):
        assert agents.scalar(field, text, 9) == text


NAMED = [
    {"ideas": "names, health, jobs", "scene": "How to Say Your Name",
     "words": [[z, "x"] for z in ("你好", "你", "我", "叫", "什么", "名字", "不客气", "谢谢")]},
    {"dialogs": [["你好", "Hello!"], ["你叫什么名字", "What is your name?"], ["我叫李明", "My name is Li Ming."], ["你好李明", "Hello, Li Ming."]]},
    {"dialogs": [["你叫我什么", "What do you call me?"], ["我叫你安娜", "I call you Anna."],
                 ["谢谢你李明", "Thank you, Li Ming."], ["不客气安娜", "You're welcome, Anna."]]},
    {"point": "叫", "broken": "我安娜叫", "grammar": "Put 叫 between the person and the name.", "homework": "Tell Li Ming your name",
     "examples": [["我叫安娜", "My name is Anna."], ["你叫王芳", "Your name is Wang Fang."]]},
]


def test_a_person_can_say_a_name(tool):
    ask = lambda text: BLIND(text, ("我安娜叫",))
    data, sent, passed = run(tool, [*NAMED, FINE, ask, OK], 1)
    assert passed and data["body"]["dialogs"][2][0] == "我叫李明"
    assert "Li Ming" in sent[1] and "安娜" in sent[3]  # both writers see which names are open
    assert starter.unknown("我叫王伟", {"我", "叫"}) == "王伟"


def test_names_are_safe_and_never_taught():
    from acl_factory import readings

    for z, english in starter.NAMES.items():
        assert not readings.doubts(z) and not readings.doubts("我叫" + z)
        assert not any(w in z for w in starter.GLOSS)  # 大 would hide in 大卫
        assert not agents.has_pinyin(f"Meet {english} today")
    assert agents.has_pinyin("Say ming today")
    plan = {"starter": {"open": [], "grammar": []}}
    assert "words[0]" in starter.topic_defects(plan, "How to Meet Anna", [["安娜", "Anna"], ["周末", "weekend"]])


@pytest.mark.parametrize("talk", ["请喝茶|谢谢|好喝吗?|很好喝", "你有茶吗?|没有|水呢?|有水", "明天你来吗?|几点?|十点|好我来"])
def test_short_natural_talk_is_kept_while_turns_are_short(talk):
    from acl_factory import dialogue_generation

    rows = [[z.rstrip("?"), "Really?" if z.endswith("?") else "Yes."] for z in talk.split("|")]

    def write(plan):
        s = {"split": True, "body": {"scene": "T", "words": [[z, "x"] for z in "请 喝 茶 好 有 水 来 明天".split()]},
             "pending": {}, "fix": {}, "owners": {}}
        api = type("Api", (), {"course_plan": {"limit": 10, **plan}, "history": dict.fromkeys("谢谢 吗 很 你 没 没有 呢 几 点 十 我".split()),
                               "verified": [], "measurements": {}})()
        return dialogue_generation.accept({"dialogs": rows}, s, api, (), None, "m"), api.measurements["error_codes"]

    assert write({"closed": True, "turn_max": 8}) == (True, [])
    assert write({"closed": True, "turn_max": 10}) == (False, ["TOO_THIN"])
    assert write({}) == (False, ["TOO_THIN"])


def test_writer_is_never_asked_for_an_ending_it_may_not_use(tool):
    _, sent, passed = run(tool, [*ONE, FINE, BLIND, OK], 1)
    assert passed and not any(x in sent[1] for x in ("natural ending", "吧", "呢"))
    assert story.rules() == story.RULES and "(吗 吧 了 呢)" in story.RULES
    assert "ending" not in story.rules({"我"}) and "吧" in starter.GLOSS


def test_writer_learns_why_a_whole_talk_was_refused(tool, anytopic):
    single = {"dialogs": [["你好", "Hello!"], ["你好吗他好吗", "Are you well? Is he?"], ["他", "Him."], ["谢谢", "Thanks."]]}
    data, sent, passed = run(tool, [ONE[0], single, *ONE[1:], FINE, BLIND, OK], 1)
    assert passed and "REBUILD_CONTEXT need two turns longer" in sent[2]
    # Together the talks must use nearly all new words: here 我, 他, 很 and 谢谢 are missing.
    first = {"dialogs": [["你好你好", "Hello, hello!"], ["你好吗", "How are you?"], ["你好好", "You are good."], ["好你好", "Good. Hello."]]}
    left = {"dialogs": [["好你好你好", "Good. Hello, hello."], ["好吗好吗", "Is it good?"], ["好好好", "Good, good."], ["你好你", "Good, and you."]]}
    data, sent, passed = run(tool, [ONE[0], first, left, *ONE[2:], FINE, BLIND, OK], 1)
    assert passed and "REBUILD_CONTEXT cover targets" in sent[3] and "谢谢" in sent[3].split("REBUILD_CONTEXT")[1][:60]


def test_new_word_is_shown_in_a_sentence_of_its_own():
    a, b = Phrase("不", "bù", "not"), Phrase("不客气", "bú kè qi", "you're welcome")
    one, two = Phrase("不客气李明", "bú kè qi lǐ míng", "You're welcome, Li Ming."), Phrase("我不忙", "wǒ bù máng", "I'm not busy.")
    assert starter.groups([a, b], [one, two]) == [([b], one), ([a], two)]
    assert starter.groups([a, b], [one]) == [([a, b], one)]  # still explained when there is no better one


def test_checked_tables_do_not_change_by_accident():
    """Every translation, rule and name was read by a person. After a change read it again, then update the sum."""
    from hashlib import sha256

    tables = json.dumps([starter.POOL, starter.FACTS, starter.NAMES], ensure_ascii=False)
    assert sha256(tables.encode()).hexdigest() == "034cef2c7f30ee7e2e9cdc92cde52f8378e0d58ec72e636de6fd46baa549c5e8"


def test_every_word_has_its_own_translation():
    glosses = [g for _, g in starter.POOL]
    assert not {g for g in glosses if glosses.count(g) > 1}


def test_a_lesson_needs_a_word_to_ask_with(tool, eight):
    mute = {**ONE[0], "words": [[z, "x"] for z in ("你好", "你", "我", "他", "很", "好", "谢谢")]}
    data, sent, passed = run(tool, [mute, *ONE[1:], FINE, BLIND, OK], 1)
    assert passed and data["body"]["words"][-1] == ["吗", starter.GLOSS["吗"]]
    full = {**mute, "words": [*mute["words"], ["再见", "x"]]}
    _, sent, _ = run(tool, [full, {"words": [["吗", "?"]]}, *[{}] * 6], 1, calls=8)
    assert "nobody can ask a question, include one of 吗" in sent[1]
    plan = starter.extend({"kind": "learn", "limit": 8}, [])
    rows = [[z, ""] for z in ("很", "好")]
    assert "words" in starter.topic_defects(plan, "How to Talk", rows)
    assert not starter.topic_defects(plan, "How to Talk", rows, known=["吗", "你", "我"])
    assert set(starter.ASKING) <= set(starter.GLOSS)


def test_examples_are_asked_for_in_the_length_that_is_accepted(tool):
    _, sent, passed = run(tool, [*ONE, FINE, BLIND, OK], 1)
    assert passed and "2-6 simplified Hanzi" in sent[1] and "2-6 simplified Hanzi" in sent[3]
    assert "2-8 simplified" not in "".join(sent)


def test_a_name_is_the_same_person_in_both_languages(tool):
    assert starter.misnamed("我叫李明", "My name is Tom.") and starter.misnamed("他很好", "Tom is fine.")
    assert starter.misnamed("我叫李明", "My name is John.")
    assert not starter.misnamed("你好安娜", "Hello, Anna!") and not starter.misnamed("明天见", "See you tomorrow.")
    wrong = {"dialogs": [*NAMED[1]["dialogs"][:3], ["你好李明", "Hello, Anna."]]}
    grammar = {**NAMED[3], "examples": [["我叫安娜", "My name is Tom."], NAMED[3]["examples"][1]]}
    ask = lambda text: BLIND(text, ("我安娜叫",))
    data, sent, passed = run(tool, [NAMED[0], wrong, {"dialogs": [["你好李明", "Hello, Li Ming."]]}, NAMED[2], grammar,
                                    {"examples": [["我叫安娜", "My name is Anna."]]}, FINE, ask, OK], 1)
    assert passed and "NAME 李明 is Li Ming" in sent[2] and data["body"]["examples"][0][1] == "My name is Anna."
    assert '"names"' in sent[4]  # the grammar writer sees them too


def test_word_inside_a_name_is_not_that_word():
    assert not starter.uses("安", "我叫安娜", ["安"]) and starter.uses("安", "安娜很安", ["安"])


def test_stubborn_writer_stops_early(tool):
    """Before a reviewer sees anything. A refusal that brings a new row is progress."""
    stuck = {"dialogs": [["你好", "Hello!"], ["请帮我打包", "Please pack it."], ["我很好", "I'm fine."], ["谢谢你", "Thank you."]]}
    sent = []

    def send(path, token, body):
        text = body["messages"][0]["content"]
        sent.append(text)
        answer = ONE[0]
        if "Replace ONLY" in text:
            answer = {"dialogs": [stuck["dialogs"][1]]}
        elif "Write one short talk" in text and '"vocab"' in text:
            answer = stuck
        return 200, {"model": body["model"], "usage": {"total_tokens": 9}, "choices": [
            {"finish_reason": "stop", "message": {"content": json.dumps(answer, ensure_ascii=False)}}]}

    job, used, passed = tool.trial(60, send, [f"test/{i}:free" for i in range(60)])
    data = job.state["work152"][0]["data"]
    assert not passed and data["wait_reason"] == "circles" and data["rebuilt"] == section_repair.REBUILT
    # Six talks whose repair brings the same refused line back, then the same once more with other words.
    assert used == 26 and sum("One coherent" in t for t in sent) == 12
    s = {"body": {}, "stalled": 10}
    section_repair.restart(s, 5)
    assert s["stalled"] == 0


def test_limits_of_short_talks():
    rows = lambda *z: [[x.rstrip("?"), "Really?" if x[-1] == "?" else "Yes."] for x in z]
    assert "scene" in story.scene(rows("你好", "好吗?", "很好", "再见"), story.MIN_FIRST)  # eight
    assert story.scene(rows("你好", "你好吗?", "很好", "再见"), story.MIN_FIRST) == {}  # nine
    assert story.SHORT_TURNS == 9 == course_engine.MAXLEN[1]


def test_review_lesson_hears_which_topics_were_dropped():
    s = {"body": {}, "fix": {}, "dropped": ["How to Order Tea"]}
    api = type("Api", (), {"course_plan": {"focus": ["茶"], "meanings": {"茶": "tea"}, "limit": 8, "form": "x"},
                           "history": {}, "verified": [], "correction": None})()
    assert "How to Order Tea" in section_repair.prompt(s, "words", api, "")


# Written by a free model in the trial of December 23.
HELLO = {"ideas": "How are you, thank you, goodbye", "scene": "How to Say Hello",
         "words": [[z, "x"] for z in ("你", "好", "吗", "我", "很", "谢谢", "不客气")]}
NAME = {"ideas": "How are you, What is your name, Nice to meet you", "scene": "How to say your name",
        "words": [[z, "x"] for z in ("你好", "我", "叫", "什么", "名字", "是", "吗")]}


@pytest.mark.parametrize("first,added", [(HELLO, "是"), (NAME, "你")])
def test_the_missing_basic_word_is_added_without_a_request(tool, first, added):
    data, sent, _ = run(tool, [first, *[{}] * 7], 1, calls=8)
    words = [z for z, _ in data["body"]["words"]]
    assert words == [z for z, _ in first["words"]] + [added] and "Write one short talk" in sent[1]
    assert data["body"]["words"][-1] == [added, starter.GLOSS[added]]
    assert starter.questions(words) >= 2


def test_a_full_list_without_a_basic_word_is_asked_again(tool, eight):
    full = {**NAME, "words": [*NAME["words"], ["再见", "x"]]}
    data, sent, _ = run(tool, [full, {"words": [["你", "you"]]}, *[{}] * 6], 1, calls=8)
    assert "include 你" in sent[1] and "你" in [z for z, _ in data["body"]["words"]]


def test_word_lists_that_can_carry_two_talks():
    plan = {"open": starter.words_open(()), "grammar": []}
    for words in ("你好 你 我 他 很 好 吗 谢谢", "你好 你 我 叫 什么 名字 不客气 谢谢", "你 我 是 老师 学生 吗 呢"):
        assert not starter.starved(plan, words.split(), ())
    assert "only one question" in starter.starved(plan, "你 好 吗 我 很 谢谢 不客气".split(), ())
    # Later lessons keep the questions of the earlier ones.
    assert not starter.starved({"open": ["茶", "喝"]}, ["茶", "喝"], ("你", "我", "好", "吗", "很"))


def scene_state(plan=None):
    s = {"split": True, "body": {"scene": "T", "words": [[z, "x"] for z in "你好 你 我 叫 什么 名字 是 吗".split()]},
         "pending": {}, "fix": {}, "owners": {}}
    api = type("Api", (), {"course_plan": {"limit": 8, "closed": True, "turn_max": 6}, "history": {}, "verified": [], "measurements": {}})()
    return s, api


def test_one_useless_repair_starts_the_talk_again():
    from acl_factory import dialogue_generation as d

    s, api = scene_state()
    put = lambda *rows, **k: d.accept({"dialogs": [list(r) for r in rows]}, s, api, (), None, "m", **k)  # noqa: E731
    first = [("你好我叫李明", "Hello, I'm Li Ming."), ("你叫什么名字", "What's your name?"), ("他忙吗", "Is he busy?"), ("我叫汤姆", "I'm Tom.")]
    assert not put(*first) and s["candidates"]["dialog1"]["rows"][0] and "rebuilt" not in s  # one bad line is repaired
    # A cut answer is not the writer's mistake.
    assert not put(("他很忙", "He is busy."), partial=True) and "failed" not in s["candidates"]["dialog1"]
    assert not put(("他累吗", "Is he tired?")) and s["candidates"]["dialog1"]["rows"][0]  # one line of four gets another writer
    assert not put(("他好吗", "How is he?"))
    talk = s["candidates"]["dialog1"]
    assert talk["rows"] == [None] * 4 and s["rebuilt"] == 1
    assert "write another talk" in talk["errors"]["scene"] and "他" in talk["errors"]["scene"]


def test_two_bad_lines_are_not_repaired():
    """A talk with half of its lines missing is no talk. The next model writes a new one."""
    from acl_factory import dialogue_generation as d

    s, api = scene_state()
    rows = [("你好我叫李明", "Hello, I'm Li Ming."), ("我很忙", "I'm busy."), ("他忙吗", "Is he busy?"), ("我叫汤姆", "I'm Tom.")]
    assert not d.accept({"dialogs": [list(r) for r in rows]}, s, api, (), None, "m")
    assert s["candidates"]["dialog1"]["rows"] == [None] * 4 and s["rebuilt"] == 1


def test_the_same_refused_line_is_not_repaired_twice():
    """The lines around it ask for it, so the talk is written anew at once."""
    from acl_factory import dialogue_generation as d

    s, api = scene_state()
    put = lambda *rows: d.accept({"dialogs": [list(r) for r in rows]}, s, api, (), None, "m")  # noqa: E731
    put(("你好我叫李明", "Hello, I'm Li Ming."), ("我很好", "I'm fine."), ("你好李明", "Hello, Li Ming."), ("我叫汤姆", "I'm Tom."))
    put(("我很好", "I'm very well."))
    assert s["rebuilt"] == 1 and s["candidates"]["dialog1"]["rows"] == [None] * 4


def test_a_repair_that_helps_does_not_count():
    from acl_factory import dialogue_generation as d

    s, api = scene_state()
    put = lambda *rows: d.accept({"dialogs": [list(r) for r in rows]}, s, api, (), None, "m")  # noqa: E731
    s["candidates"] = {"dialog1": {"rows": [["你好我叫李明", "Hello, I'm Li Ming."], None, None, ["我叫汤姆", "I'm Tom."]], "by": ["m", None, None, "m"], "errors": {}}}
    put(("你叫什么名字", "What's your name?"), ("他好吗", "How is he?"))
    assert "failed" not in s["candidates"]["dialog1"] and s["candidates"]["dialog1"]["rows"].count(None) == 1


def test_a_timing_edit_never_drops_the_approved_talk():
    from acl_factory import dialogue_generation as d

    s, api = scene_state()
    api.correction = {"attempt": 0}
    s["candidates"] = {"dialog1": {"rows": [["你好", "Hello."], None, ["我是李明", "I'm Li Ming."], ["你好李明", "Hello, Li Ming."]], "by": ["a"] * 4, "errors": {}}}
    for _ in range(4):
        d.accept({"dialogs": [["我很好", "I'm fine."]]}, s, api, (), None, "m")
    assert s["candidates"]["dialog1"]["rows"].count(None) == 1 and "rebuilt" not in s
