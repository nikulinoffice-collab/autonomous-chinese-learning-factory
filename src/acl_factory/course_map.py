"""The map of the course: what every lesson is for, course_map.txt. Levels and topics follow the HSK syllabus of 2025.

It holds no title, no word list and no line of a talk. The factory makes them up itself.
"""

import re
from functools import lru_cache
from pathlib import Path

from . import hsk

DAYS = 7
HANZI = re.compile("[一-鿿]+")


def forms(title):
    """The Chinese words of a rule, from the part of its title after the colon: 会 or 能, 从 with 到."""
    named = title.rpartition(":")[2]
    return [parts for part in re.split(r", | и ", named if HANZI.search(named) else title) if (parts := HANZI.findall(part))]


def read(text):
    """One row for every week. A week without new words has no skills."""
    out = []
    for block in text.strip().split("\n\n")[2:]:
        head, *rows = block.splitlines()
        level, theme = re.fullmatch(r"# HSK (\d) \| (.+)", head).groups()
        week = {"level": int(level), "theme": theme, "goals": [], "rules": []}
        for row in rows:
            if row.startswith("= "):
                title, pattern, fact = row[2:].split(" | ")
                week["rules"].append({"pattern": pattern, "fact": fact, "forms": forms(title)})
            elif row[0] not in "+~>":
                week["goals"].append(row.split(" | ")[1:])
        out.append(week)
    return out


@lru_cache(1)
def weeks():
    return read(Path(__file__).with_name("course_map.txt").read_text("utf8"))


def sizes():
    """Weeks of every level on the map."""
    return tuple(sum(w["level"] == level for w in weeks()) for level in range(1, weeks()[-1]["level"] + 1))


def again(number, turn):
    """Two lessons of this week that a lesson without new words comes back to: [step, goal] twice."""
    goals = weeks()[number]["goals"]
    out = []
    for k in (2 * turn, 2 * turn + 1):
        round_, day = k // len(goals), k % len(goals)
        day = (day + round_ // 2) % len(goals)
        out.append([number * DAYS + day, goals[day][round_ % 2]])
    return out


def review(number, day):
    """The same for a week without new words. It looks back to the last one, at the end of a level to its beginning."""
    course = weeks()
    level = course[number]["level"]
    last = number + 1 == len(course) or course[number + 1]["level"] != level
    start = number
    while start and course[start - 1]["level"] == level and (last or course[start - 1]["goals"]):
        start -= 1
    back = [n for n in range(start, number) if course[n]["goals"]]
    out = []
    for k in (2 * day, 2 * day + 1):
        n = back[k * len(back) // (2 * DAYS)]
        goals = course[n]["goals"]
        out.append([n * DAYS + k % len(goals), goals[k % len(goals)][(k + day) % 2]])
    return out


def lesson(step):
    """What this lesson is for, or None after the last week of the map."""
    number, day = divmod(step, DAYS)
    if number >= len(weeks()):
        return None
    goals, rules = weeks()[number]["goals"], weeks()[number]["rules"]
    if day < len(goals):
        return {"kind": "learn", "goals": list(goals[day]), "rule": None, "sources": []}
    # Goals come back together with the words that were taught for them.
    found = again(number, day - len(goals)) if goals else review(number, day)
    return {
        "kind": "assessment" if day == DAYS - 1 else "practice",
        "goals": [goal for _, goal in found],
        "rule": rules[day - len(goals)] if goals and day < len(goals) + len(rules) else None,
        "sources": [source for source, _ in found],
    }


def pieces(rule):
    """The words of a rule one by one. 一点儿也不 is no word, 一点儿 is."""
    parts = [part for alternative in (rule or {}).get("forms", ()) for part in alternative]
    return list(dict.fromkeys(z for part in parts for z in ([part] if len(part) < 4 else hsk.split(part))))


def shown(rule, sentence):
    """Does the sentence show the rule? One of its forms is enough, 从 needs its 到."""
    found = [all(sentence.count(part) >= parts.count(part) for part in parts) for parts in rule["forms"]]
    return any(found) or not found
