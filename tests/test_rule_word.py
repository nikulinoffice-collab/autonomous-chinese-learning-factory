"""The second trial of lesson 1 on December 24 had both talks and then spent six answers on a false rule about 认识.
The answers are the real ones, no network."""

import json
from types import SimpleNamespace

import pytest
from test_starter import BLIND, FINE, OK, reply, tool  # noqa: F401
from test_whole_lessons import FREE, LESSONS

from acl_factory import course_engine, grammar_lab, section_repair, story

WORDS = [["吗", "question ending"], ["你好", "hello"], ["我", "I"], ["是", "am, is or are"], ["很", "very"], ["高兴", "happy"],
         ["认识", "meet or know"], ["你", "you"], ["好", "good"], ["呢", "and what about"], ["谢谢", "thank you"]]
FALSE = {"point": "认识", "grammar": "Use 认识 after a greeting to express meeting someone.", "homework": "Say hello and name",
         "broken": "认识你好", "examples": [["你好认识安娜", "Hello, nice to meet Anna."], ["你好，认识王芳", "Hello, nice to meet Wang Fang."]]}


def state(words=WORDS, **more):
    plan, _ = course_engine.prepare([], {})
    body = {"scene": "How to Introduce Yourself", "words": words, "dialogs": [["你好我是李明", "Hi, I am Li Ming."]] * 8}
    return {"body": body, "fix": {}, "slots": {}, **more}, SimpleNamespace(course_plan=plan, history={}, verified=[], correction=None)


def test_the_rule_is_about_a_grammar_word():
    s, api = state()
    text = section_repair.prompt(s, "grammar", api, "")
    assert "the one word of new_grammar_words" in text and '"new_grammar_words":["吗","是","很","呢"]' in text
    why = grammar_lab.problem(FALSE, FALSE["grammar"], FALSE["examples"], s, api)
    assert "认识" in why and "吗 是 很 呢" in why and "rule" not in s


def test_a_lesson_without_new_grammar_words_may_take_any():
    s, api = state([["周末", "weekend"], ["旅游", "travel"], ["认识", "know"], ["你", "you"], ["我", "I"], ["茶", "tea"]])
    text = section_repair.prompt(s, "grammar", api, "")
    assert "the one word from vocab or known" in text and "new_grammar_words" not in text


def test_a_refused_word_does_not_come_back():
    s, api = state(refused_points=["是"])
    assert grammar_lab.points(s) == ["吗", "很", "呢"]
    assert '"refused_words":["是"]' in section_repair.prompt(s, "grammar", api, "")
    s, api = state([["周末", "weekend"], ["你", "you"], ["我", "I"], ["去", "go"]], refused_points=["去"])
    assert "was refused" in grammar_lab.problem({"point": "去", "broken": "周末去我"}, "Put 去 before the place", [["我周末去", "I go."]], s, api)


def test_the_kept_draft_of_the_trial_goes_on():
    """It holds the false rule. The next request asks for another one, not for more examples of it."""
    text = "After greeting, use 认识 to say you meet someone."
    s, api = state(rule={"point": "认识", "broken": "认识你好", "text": text, "paused": ""}, rule_fails=0)
    s["slots"] = {"grammar": {"grammar": text, "homework": "Say hello and name", "examples": [None, None]}}
    asked = section_repair.prompt(s, "grammar", api, "")
    assert '"point":"ZH"' in asked and '"fixed":{"homework"' in asked and "认识 has no rule of its own" in asked
    assert s["rule_fails"] == 1 and "rule" not in s


def write(tool, answers, calls=16):  # noqa: F811
    answers, sent = [*LESSONS[1][:2], *answers], []

    def send(path, token, body):
        sent.append(body["messages"][0]["content"])
        return 200, {"model": body["model"], "usage": {"total_tokens": 9}, "choices": [
            {"finish_reason": "stop", "message": {"content": reply(answers, sent[-1])}}]}, {}

    job, _, passed = tool.trial(calls, send, list(FREE))
    return job.data(), sent, passed


def test_examples_that_fail_twice_end_the_rule(tool):  # noqa: F811
    good = LESSONS[1][2]
    lost = {"point": "很", "broken": "很好我", "grammar": "很 always ends the sentence.", "homework": good["homework"], "examples": [["我好很", "x1"], ["很", "x"]]}
    rule = {**good, "point": "吗", "broken": "吗安娜好", "grammar": "Put 吗 at the end to ask a question.", "examples": [["安娜好吗", "Is Anna well?"], ["汤姆累吗", "Is Tom tired?"]]}
    data, sent, passed = write(tool, [lost, {"examples": [["很", "x"], ["打包", "x"]]}, rule, FINE, lambda t: BLIND(t, ("吗安娜好",)), OK])
    context = sent[4].split("Data only ")[1]
    assert "take another word" in context and json.loads(context)["refused_words"] == ["很"]
    assert passed and data["body"]["grammar"] == rule["grammar"] and data["rule_fails"] == 1 and len(sent) == 8


@pytest.mark.parametrize("z,e,bad", [("你好认识安娜", "Hello, nice to meet Anna.", True), ("认识安娜很高兴", "Nice to meet Anna.", False)])
def test_nice_to_meet_somebody_by_name(z, e, bad):
    assert bool(story.unsaid(z, e)) == bad
