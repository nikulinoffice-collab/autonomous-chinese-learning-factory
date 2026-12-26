"""How hard a word is: its level in the official HSK syllabus of 2025, hsk.txt."""

from functools import lru_cache
from pathlib import Path

TOP = 7  # stands for 7 to 9
ABOVE = 2  # new words of the next level that one lesson may bring, a living talk needs a few
LEFT = 40  # with fewer new words left at a level the next one opens, or a lesson could not be filled


@lru_cache(1)
def table():
    out = {}
    for row in Path(__file__).with_name("hsk.txt").read_text("utf8").splitlines():
        if row[0] != ";":
            level, *words = row.split()
            out |= dict.fromkeys(words, int(level))
    return out


# The syllabus lists 没有 and leaves the rest to common sense. It has 英国, 中文, 问题.
PLAIN = {"没": "没有", "英语": "中文", "不是": "是", "没问题": "问题", "英文": "中文"}


def find(z):
    """一点 stands in the syllabus as 一点儿, 没 only inside 没有."""
    levels = table()
    return next((levels[x] for x in (z, z + "儿", z.removesuffix("儿"), PLAIN.get(z)) if x in levels), None)


def parts(z):
    """The easiest way to read this as words of the syllabus: the hardest level in it and the words, or None."""
    best = [(0, 0, ())]
    for end in range(1, len(z) + 1):
        options = [
            (max(best[start][0], hard), best[start][1] + 1, (*best[start][2], z[start:end]))
            for start in range(end)
            if best[start] and (hard := find(z[start:end])) is not None
        ]
        best.append(min(options, default=None))
    return best[-1]


def level(z):
    """0 for a name of a place, 1 to 7, or 8 when nobody knows. 中国人 is in no list and as hard as 中国 and 人."""
    if (own := find(z)) is not None:
        return own
    whole = parts(z)
    return whole[0] if whole else TOP + 1


def split(z):
    whole = parts(z)
    return list(whole[2]) if whole else [z]


@lru_cache(1)
def characters():
    """Every character with the level of the easiest word it is in."""
    out = {}
    for z, n in sorted(table().items(), key=lambda x: -x[1]):
        out |= dict.fromkeys(z, n)
    return out


def everyday(z):
    """可乐 and 橙汁 are in no list, yet the learner meets their characters in 可以, 音乐 and 果汁. 认 alone is only a piece of a word."""
    return len(z) > 1 and all(characters().get(ch, TOP) < TOP for ch in z)


def made(z, known):
    """好看, 这个 and 一点儿 bring nothing new after 好, 看, 这, 个 and 一点, so no lesson can teach them any more."""
    if z in known or z + "儿" in known or (z.endswith("儿") and z[:-1] in known):
        return True
    ends = [True]
    for end in range(1, len(z) + 1):
        ends.append(any(ends[start] and z[start:end] in known for start in range(end)))
    return ends[-1]


def covered(lessons):
    """Return syllabus entries present in explicit vocabulary or a full phrase.

    Matching is performed inside each Chinese phrase.  Concatenating adjacent
    phrases creates false words across punctuation, which previously made the
    course coverage check overstate its result.
    """
    out = set()
    for lesson in lessons:
        out.update(lesson.get("words", {}))
        out.update(lesson.get("new", {}))
        for key in ("talks", "examples", "recall", "questions"):
            rows = [row for talk in lesson.get(key, ()) for row in talk] if key == "talks" else lesson.get(key, ())
            for row in rows:
                if isinstance(row, list) and row:
                    text = "".join(ch for ch in row[0] if "一" <= ch <= "鿿")
                    # HSK entries are short.  Enumerating bounded substrings
                    # avoids joining adjacent phrases and stays linear in the
                    # size of the catalogue.
                    for start in range(len(text)):
                        for end in range(start + 1, min(len(text), start + 5) + 1):
                            token = text[start:end]
                            if find(token) is not None:
                                out.add(token)
    return out


def missing(lessons, maximum=6):
    """Syllabus entries absent from the bounded phrase-aware coverage set."""
    out = covered(lessons)
    return sorted((word, level) for word, level in table().items() if 1 <= level <= maximum and word not in out)


def ceiling(week, known):
    """The hardest level that is open in a week of this level."""
    new = [n for z, n in table().items() if n and not made(z, known)]
    while week < TOP and sum(n <= week for n in new) < LEFT:
        week += 1
    return week


def too_hard(words, limit, free=()):
    """The words a lesson of this level cannot take. The first few of the next level are fine, and so are a few that no list has."""
    out, more = [], 0
    for z in words:
        n = 1 if z in free else level(z)
        if n > TOP and everyday(z):
            n = limit + 1
        more += n == limit + 1
        if n > limit + 1 or (n == limit + 1 and more > ABOVE):
            out.append(z)
    return out
