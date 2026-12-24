"""The course map as it is written: every week complete, nothing twice, every exam task trained."""

import json
import re
from collections import Counter
from pathlib import Path

from acl_factory import starter

ROOT = Path(__file__).resolve().parents[1]
HANZI, RUSSIAN = re.compile("[\u4e00-\u9fff]"), re.compile("[а-яё]", re.I)
# HSK 2025: new words of the levels 1 to 6.
WORDS = (300, 200, 500, 1000, 1600, 1800)


def blocks():
    return (ROOT / "src/acl_factory/course_map.txt").read_text().strip().split("\n\n")


def sections():
    out = {}
    for row in blocks()[1].splitlines():
        level, code, task = re.fullmatch(r"% (\d) ([LRWS]\d) \| (.+)", row).groups()
        out.setdefault(int(level), {})[code] = task
    return out


def weeks():
    """One row for every week. A week without new words has only its exam sections."""
    out = []
    for block in blocks()[2:]:
        head, *rows = block.splitlines()
        level, theme = re.fullmatch(r"# HSK (\d) \| (.+)", head).groups()
        week = dict(level=int(level), theme=theme, skills=[], small="", rules=[], exam=[])
        for row in rows:
            mark, text = row[0], row[2:]
            if mark == "+":
                week["small"] = text
            elif mark == "=":
                week["rules"].append(text.split(" | "))
            elif mark == "~":
                week["exam"] = [part.split(" ", 1) for part in text.split(" | ")]
            elif mark == ">":
                week["exam"] = [[code, ""] for day in text.split() for code in day.split("+")]
                assert len(text.split()) == 7, theme
            else:
                week["skills"].append(row.split(" | "))
        out.append(week)
    return out


def taught():
    return [w for w in weeks() if w["skills"]]


def test_every_week_is_complete_and_counted():
    course = weeks()
    assert f"Недель: {len(course)}, уроков: {7 * len(course)}." in blocks()[0]
    for w in taught():
        assert len(w["skills"]) + len(w["rules"]) == 5 and w["small"] and w["exam"], w["theme"]
        assert all(len(row) == 3 and all(row) for row in w["skills"]), w["theme"]
        # The fourth part says how a sentence shows the rule, when its words alone do not.
        assert all(len(row) in (3, 4) and all(row) for row in w["rules"]), w["theme"]


def test_the_levels_go_up_and_have_room_for_their_words():
    """The map counts on 6 new words in a lesson of level 1, 7 at 2 and 3, 8 above. The writer is asked for 6 to 8 at every level."""
    levels = [w["level"] for w in weeks()]
    assert levels == sorted(levels) and set(levels) == set(range(1, 7))
    for level, words in enumerate(WORDS, 1):
        lessons = sum(len(w["skills"]) for w in taught() if w["level"] == level)
        each = words / lessons
        assert starter.LEAST - 0.5 <= each <= starter.ASKED + 0.1, (level, each)


def test_every_exam_section_is_trained():
    table = sections()
    # Writing starts at level 2 and speaking at level 3 of HSK 3.0.
    assert [sorted({code[0] for code in table[n]}) for n in (1, 2, 3)] == [["L", "R"], ["L", "R", "W"], ["L", "R", "S", "W"]]
    for level, codes in table.items():
        used = Counter(code for w in taught() if w["level"] == level for code, _ in w["exam"])
        assert set(used) == set(codes) and min(used.values()) >= 2, (level, used)
        rest = [w for w in weeks() if w["level"] == level and not w["skills"]]
        assert rest and weeks()[max(i for i, w in enumerate(weeks()) if w["level"] == level)] == rest[-1]
        assert all({code for code, _ in w["exam"]} == set(codes) for w in rest)


def test_nothing_is_taught_twice():
    course = taught()
    skills = [row for w in course for row in w["skills"]]
    goals = [goal for row in skills for goal in row[1:]]
    tasks = [task for w in course for _, task in w["exam"]]
    rules = [row[1] for w in course for row in w["rules"]]
    for found in ([w["theme"] for w in weeks()], [row[0].lower() for row in skills], goals, rules, tasks):
        assert len(found) == len(set(found)), [x for x, n in Counter(found).items() if n > 1]


def test_a_small_form_is_new_once():
    seen = {}
    for number, w in enumerate(taught(), 1):
        for form in [] if w["small"] == "older forms again" else re.split(r"; |, | and ", w["small"]):
            if len(HANZI.findall(form)) > 1:
                assert form not in seen, (form, seen.get(form), number)
                seen[form] = number
    assert len(seen) > 300


def test_the_goals_are_english_and_the_rules_simplified():
    traditional = json.loads((ROOT / "src/acl_factory/simplified.json").read_text())
    for w in taught():
        english = [g for row in w["skills"] for g in row[1:]] + [task for _, task in w["exam"]]
        assert not any(HANZI.search(g) or RUSSIAN.search(g) for g in english), w["theme"]
        assert not any(RUSSIAN.search(x) for x in (w["small"], *(x for rule in w["rules"] for x in rule[1:])))
        assert not [c for x in (w["small"], *(x for rule in w["rules"] for x in rule)) for c in x if c in traditional]
