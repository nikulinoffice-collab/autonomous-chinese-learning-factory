"""The draft of the course map: every week complete, nothing twice, rules in simplified characters."""

import json
import re
from pathlib import Path

from acl_factory import starter

ROOT = Path(__file__).resolve().parents[1]
HANZI, RUSSIAN = re.compile("[\u4e00-\u9fff]"), re.compile("[а-яё]", re.I)


def weeks():
    out = []
    for block in (ROOT / "docs/course_map.txt").read_text().split("\n\n")[1:]:
        head, *skills, small, rule = block.strip().splitlines()
        level, theme = re.fullmatch(r"# HSK (\d) \| (.+)", head).groups()
        assert small.startswith("+ ") and rule.startswith("= "), theme
        out.append((int(level), theme, [row.split(" | ") for row in skills], small[2:], rule[2:].split(" | ")))
    return out


def test_the_map_covers_a_thousand_lessons():
    course = weeks()
    assert 7 * len(course) >= 1000 > 7 * (len(course) - 1)
    assert all(len(skills) == 4 for _, _, skills, _, _ in course)
    assert all(len(row) == 3 and all(row) for *_, skills, _, rule in course for row in [*skills, rule])


def test_the_levels_go_up_and_leave_time_for_their_words():
    """HSK 2025 adds 300, 200, 500, 1000 and 1600 words at levels 1 to 5, a lesson takes 12 at most (starter.MOST)."""
    levels = [w[0] for w in weeks()]
    assert levels == sorted(levels) and set(levels) == set(range(1, 7))
    for level, words in enumerate((300, 200, 500, 1000, 1600), 1):
        assert 4 * starter.ASKED * levels.count(level) >= 0.9 * words <= 4 * starter.MOST * levels.count(level)


def test_nothing_is_taught_twice():
    course = weeks()
    skills = [row for w in course for row in w[2]]
    goals = [goal for row in skills for goal in row[1:]]
    for found in ([w[1] for w in course], [row[0].lower() for row in skills], goals, [w[4][1] for w in course]):
        assert len(found) == len(set(found))


def test_a_small_form_is_new_once():
    seen = {}
    for number, (*_, small, rule) in enumerate(weeks(), 1):
        for form in [] if small == "older forms again" else re.split(r"; |, | and ", small):
            if len(HANZI.findall(form)) > 1:
                assert form not in seen, (form, seen.get(form), number)
                seen[form] = number
    assert len(seen) > 300


def test_the_goals_are_english_and_the_rules_simplified():
    traditional = json.loads((ROOT / "src/acl_factory/simplified.json").read_text())
    for _, _, skills, small, rule in weeks():
        assert not any(HANZI.search(g) or RUSSIAN.search(g) for row in skills for g in row[1:])
        assert not any(RUSSIAN.search(x) for x in (small, *rule[1:]))
        assert not [c for x in (small, *rule) for c in x if c in traditional]
