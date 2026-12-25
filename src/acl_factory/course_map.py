"""The map of the course: what every lesson is for, course_map.txt. Levels and topics follow the HSK syllabus of 2025.

It holds no title, no word list and no line of a talk. The factory makes them up itself.
"""

import re
from functools import lru_cache
from pathlib import Path

from . import hsk

DAYS = 7
HANZI = re.compile("[一-鿿]+")
EXAM, WORDS, OLD = "Пробный экзамен", "Повторение слов", "Повторение HSK"  # how weeks without goals are called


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
                title, pattern, fact, *shape = row[2:].split(" | ")
                week["rules"].append({"pattern": pattern, "fact": fact, "forms": forms(title)} | ({"shape": shape[0].split(" / ")} if shape else {}))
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
    """The same for a week without new words. It looks back to the last one, a trial exam to the beginning of its level.

    A week that only brings words back looks to any week without goals before it. The other weeks look past it.
    """
    course = weeks()
    level = course[number]["level"]
    last = course[number]["theme"].startswith(EXAM) or number + 1 == len(course)
    stops = (WORDS, EXAM, OLD) if course[number]["theme"].startswith(WORDS) else (EXAM, OLD)
    start = number
    while start and course[start - 1]["level"] == level and (last or not course[start - 1]["theme"].startswith(stops)):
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
    """The words of a rule one by one, also those that only its pattern names. 一点也不 is no word, 一点 is."""
    if not rule:
        return []
    named = [part for alternative in rule.get("forms", ()) for part in alternative] + HANZI.findall(rule.get("pattern", ""))
    return list(dict.fromkeys(z for part in named for z in ([part] if hsk.find(part) is not None else hsk.split(part))))


# How a map row describes the shape of its rule, word by word. A row without a shape needs its words in their order.
#   是 or 但是|但   this word, or one of these       V A N C T Q D M   a word of this kind, see kinds
#   +               any word                          V-好              of this kind, but not this word
#   …  ……           a few words, …… also of the next two lines          $   the end of the line
#   ~               the rest is a pattern for the characters of one line
#   shapes are divided by " / ", one of them is enough
TIME = re.compile(".*(?:天|早上|上午|中午|下午|晚上|晚|现在|点|半|刻|分|分钟|小时|年|月|号|日|周末|周.|星期.|时候|以前|以后|星期|早)")
NUMBER = re.compile("[一二两三四五六七八九十百千万零半几]+|十几|几十")
ASKED = re.compile("谁|什么|哪.?|怎么|什么时候|多少|几")
COUNTERS = frozenset("个 杯 瓶 碗 盘 盒 箱 袋 桌 车 站 家 门 天 年 个月 小时 星期".split())  # nouns that count too
KINSHIP = frozenset("妈妈 爸爸 哥哥 姐姐 弟弟 妹妹 爷爷 奶奶 谢谢 常常 刚刚 慢慢 渐渐 往往 偏偏 仅仅".split())


def words(line):
    """The words of a line. What no list knows is cut into the words it is made of: 听懂了 is 听, 懂, 了."""
    from . import readings, starter

    known, before = {*starter.GLOSS, *starter.NAMES}, ""
    for z in readings.cut("".join(HANZI.findall(line))):
        # 十几个人 are ten and more people, 个人 alone is an individual.
        row = ["个", "人"] if z == "个人" and NUMBER.fullmatch(before) else [z] if z in known or hsk.find(z) is not None else hsk.split(z)
        yield from row
        before = z


def kinds(z, sound=""):
    from . import readings

    kind = readings.kind(z)
    twice = re.fullmatch("(.{1,2})[一了]?\\1", z)
    return "".join(
        letter
        for letter, fits in (
            ("V", "v" in kind and z not in readings.MODAL and z not in ("是", "有", "没有", "在", "得")),
            ("A", "a" in kind),
            ("N", NUMBER.fullmatch(z)),
            ("C", z in readings.official()["measures"] or z in COUNTERS),
            ("T", TIME.fullmatch(z)),
            ("Q", ASKED.fullmatch(z)),
            ("D", twice and z not in KINSHIP and "v" in readings.kind(twice[1])),
            ("M", z == "得" and sound == "děi"),
        )
        if fits
    )


@lru_cache(4096)
def tagged(line):
    """说得很好 becomes 说/V 得/ 很/ 好/VA."""
    from . import readings

    out, at, sounds, found = "", 0, readings.read("".join(HANZI.findall(line))), list(words(line))
    # A verb said twice is one thing here: 看看, 试一试.
    k = 0
    while k < len(found):
        z = found[k]
        for size in (3, 2):
            row = found[k : k + size]
            if len(row) == size and row[0] == row[-1] and (size == 2 or row[1] in ("一", "了")) and "D" in kinds("".join(row)):
                z = "".join(row)
                k += size - 1
                break
        out += f"{z}/{kinds(z, sounds[at])} "
        at += len(z)
        k += 1
    return out


@lru_cache(1024)
def compiled(shape):
    """One shape as a pattern over tagged lines, which are joined with a |."""
    if shape.startswith("~"):
        return re.compile(shape[1:])
    word, out = "[^/ |]+", ""
    for part in shape.split():
        if part == "…":
            out += f"(?:{word}/\\w* )*?"
        elif part == "……":
            out += f"(?:{word}/\\w* )*?(?:\\|(?:{word}/\\w* )*?){{0,2}}"
        elif part == "$":
            out += "(?=\\||$)"
        elif part == "+":
            out += f"{word}/\\w* "
        elif re.fullmatch("[A-Z](?:\\|[A-Z])*(?:-.+)?", part):
            letters, _, but = part.partition("-")
            out += (f"(?!(?:{but})/)" if but else "") + f"{word}/\\w*[{letters.replace('|', '')}]\\w* "
        else:
            # The lists may cut 不得不 into three words. 是 inside 但是 never starts a word.
            loose = re.sub("(?<=[一-鿿])(?=[一-鿿])(?![^\\[]*\\])", "(?:/\\\\w* )?", part)
            out += f"(?:{loose})/\\w* "
    return re.compile("(?:^|(?<=[ |]))" + out)


def shapes(rule):
    return rule.get("shape") or [" …… ".join(parts) for parts in rule["forms"]]


def shown(rule, lines):
    """Do these lines show the rule? Whole words count: 你好 does not show 好."""
    lines = [lines] if isinstance(lines, str) else [z for z in lines if z]
    lines = ["".join(HANZI.findall(z)) for z in lines]
    joined = "|".join(map(tagged, lines))
    options = shapes(rule)
    return not options or any(
        any(compiled(x).search(z) for z in lines) if x.startswith("~") else bool(compiled(x).search(joined)) for x in options
    )


def spread(rule, limit):
    """首先 其次 最后 leave no room for a thought in one line of eleven characters. Then the examples share the words."""
    parts = min(rule["forms"], key=len, default=())
    size = sum(map(len, parts))
    return len(parts) > 2 and limit - size < 2 * len(parts)


def exemplified(rule, lines, limit):
    """The numbers of the example sentences that do not show the rule."""
    if not spread(rule, limit):
        return [i for i, z in enumerate(lines) if not shown(rule, z)]
    parts = min(rule["forms"], key=len)
    empty = [i for i, z in enumerate(lines) if not any(shown({"forms": [[part]]}, z) for part in parts)]
    whole = all(any(shown({"forms": [[part]]}, z) for z in lines) for part in parts)
    return empty or ([] if whole else [len(lines) - 1])
