"""The lessons written by Claude, lessons/*.json, one after another through every local check of the factory. No network.

Each lesson knows only the words of the lessons before it. The reviewer is a stub that agrees.
"""

import json
from pathlib import Path

import pytest
from test_one_talk import FREE
from test_starter import BLIND, FINE, OK, reply, tool  # noqa: F401

from acl_factory import agents, course_engine, course_map, memory, script_qa
from acl_factory.directed import estimate
from acl_factory.lesson_v2 import lesson_script

LESSONS = [x for f in sorted((Path(__file__).parents[1] / "lessons").glob("*.json")) for x in json.loads(f.read_text("utf8"))]


def plain(line):
    return agents.join_clauses(line).rstrip("。？！")


def made(tool, lesson, history):  # noqa: F811
    first = {"title": lesson["title"], "dialogs": lesson["talks"][0], "words": [*map(list, lesson.get("words", {}).items())]}
    rules = {k: lesson[k] for k in ("point", "broken", "grammar", "examples", "homework") if k in lesson}
    blind = [lambda text: BLIND(text, (lesson["broken"],))] if "broken" in lesson else []
    answers, sent = [first, {"dialogs": lesson["talks"][1], "words": first["words"]}, rules, FINE, *blind, OK], []

    def send(path, token, body):
        sent.append(body["messages"][0]["content"])
        return 200, {"model": body["model"], "usage": {"total_tokens": 9}, "choices": [
            {"finish_reason": "stop", "message": {"content": reply(answers, sent[-1])}}]}, {}

    job, _, passed = tool.trial(16, send, list(FREE), history=history)
    return job.data(), sent, passed


def test_the_lessons_follow_the_map_one_by_one():
    assert [x["number"] for x in LESSONS] == list(range(1, len(LESSONS) + 1))


def test_every_written_lesson_is_accepted_unchanged(tool):  # noqa: F811
    history, lines = [], {}
    for lesson in LESSONS:
        n = lesson["number"]
        data, sent, passed = made(tool, lesson, history)
        # Nothing had to be written again.
        assert passed and len(sent) == 5 + ("broken" in lesson), (n, data["fix"], *(z[z.index('"defects"') :][:700] for z in sent if '"defects":[[' in z or '"defects":{"' in z))
        body = data["body"]
        said = [row for talk in lesson["talks"] for row in talk]
        assert [z for z, _ in body["dialogs"]] == [plain(z) for z, _ in said], n
        assert [e for _, e in body["dialogs"]] == [e for _, e in said], n
        assert [z for z, _ in body["examples"]] == [plain(z) for z, _ in lesson["examples"]], n
        assert not {plain(z) for z, _ in said} & {*lines}, (n, {plain(z) for z, _ in said} & {*lines})
        lines |= {plain(z): n for z, _ in said}

        mem = memory.index(history)
        plan, review = course_engine.prepare(history, mem)
        if plan["kind"] != "learn":
            review = course_engine.select_due(n, mem, 7, {z for z, _ in body["words"]})
        assert plan["goals"] == course_map.lesson(n - 1)["goals"]
        unit = agents.parse(json.dumps(body), review, plan | {"policy": 152}, data["marks"])
        blocks = lesson_script(n, unit)
        estimate(blocks)
        assert script_qa.audit(n, blocks, unit)["quiz"] >= 4
        history.append(tool.record(body, history))
        print(n, body["scene"], json.dumps(body["words"], ensure_ascii=False))


@pytest.mark.parametrize("lesson", LESSONS, ids=lambda x: str(x["number"]))
def test_a_grammar_lesson_shows_the_rule_of_the_map(lesson):
    if rule := course_map.lesson(lesson["number"] - 1)["rule"]:
        assert all(course_map.shown(rule, [z for z, _ in rows]) for rows in (*lesson["talks"], lesson["examples"]))
