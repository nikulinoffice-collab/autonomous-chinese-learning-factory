"""The draft of the course map: every week complete, nothing twice, rules in simplified characters."""

import json
import re
from pathlib import Path

from acl_factory import course_engine

ROOT = Path(__file__).resolve().parents[1]
HANZI, RUSSIAN = re.compile("[\u4e00-\u9fff]"), re.compile("[а-яё]", re.I)


def weeks():
    out = []
    for line in (ROOT / "docs/course_map.txt").read_text().splitlines():
        if line.startswith(";"):
            continue
        if line.startswith("# "):
            out.append((line[2:], [], []))
        else:
            out[-1][2 if line.startswith("= ") else 1].append(line.removeprefix("= ").split(" | "))
    return out


def test_the_map_covers_a_thousand_lessons():
    course = weeks()
    assert 7 * len(course) >= 1000 > 7 * (len(course) - 1)
    assert all(len(skills) == 4 and len(rule) == 1 for _, skills, rule in course)
    assert all(len(row) == 3 and all(row) for _, skills, rule in course for row in skills + rule)
    assert course_engine.target(7 * len(course) - 1)["level"] == 6


def test_nothing_is_taught_twice():
    course = weeks()
    skills = [row for _, rows, _ in course for row in rows]
    for found in ([w[0] for w in course], [r[0].lower() for r in skills], [g for r in skills for g in r[1:]], [w[2][0][1] for w in course]):
        assert len(found) == len(set(found))


def test_the_goals_are_english_and_the_rules_simplified():
    traditional = json.loads((ROOT / "src/acl_factory/simplified.json").read_text())
    for _, skills, rule in weeks():
        assert not any(HANZI.search(g) or RUSSIAN.search(g) for row in skills for g in row[1:])
        assert not any(RUSSIAN.search(x) for x in rule[0][1:])
        assert not [c for x in rule[0] for c in x if c in traditional]
