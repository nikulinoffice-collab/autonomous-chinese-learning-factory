"""Two talks in one answer, and the code takes the livelier one that passes every check.

A long thinking model has room for one request a minute, so two talks in one request cost the lesson nothing more.
With three GPT-OSS ran out of its 4400 tokens in three requests of four (December 24).
Measured on recorded talks only (docs/SCRIPT_QUALITY.md): the order below tells a live talk from a dry one, it knows nothing
about sense. Sense is for the checks and for the reviewer.
"""

import re
from copy import deepcopy

from . import course_map, story

KEYS = ("talk_a", "talk_b")
MORE = (*KEYS, "talk_c")  # what a writer may send all the same
FLAT = frozenset("好 很好 好的 好啊 不错 你好 您好 再见 谢谢 呢 对 嗯 行".split())
NAME = re.compile(story.PEOPLE)
WARM = re.compile("吧$|太.+了|真的?|一起|怎么了|没关系|没事")


def turn(line):
    z = "".join(re.findall("[一-鿿]", line))
    return story.core(NAME.sub("", z) if NAME.sub("", z) else z)


def lively(rows):
    """How much happens in a talk: what is new in each turn, who asks, who reacts. Echoes and a bare 很好 count against it."""
    lines = [turn(r[0]) for r in rows]
    hello = [bool(re.search("你好|您好|嗨|嘿", r[0])) and not story.GREETED.sub("", NAME.sub("", "".join(re.findall("[一-鿿]", r[0])))) for r in rows]
    heard, total = set(), 0
    for i, z in enumerate(lines):
        words = {w for w in course_map.words(z) if w not in story.SMALL and w not in FLAT}
        new = words - heard
        heard |= words
        asked = bool(story.asks(z) or story.YOU_TOO.search(z))
        warm = bool(WARM.search(z))
        total += min(2, len(new)) + asked + warm
        if hello[i]:
            continue
        if not new and not asked and not warm:
            total -= 1
        if any(z.replace("也", "") == x.replace("也", "") for x in lines[:i]):
            total -= 1  # 你好，我是李明 / 你好，我是王芳
    return total


def options(data):
    """The answer once for every talk in it, each with the words of its own. Empty when the writer sent no choice."""
    talks = [data[k] for k in MORE if isinstance(data.get(k), list)]
    rows = data.get("dialogs")
    if not talks and isinstance(rows, list):
        # Three talks in one place, in a row or as three lists.
        if len(rows) == 12 and all(isinstance(r, list) and len(r) == 2 and isinstance(r[0], str) for r in rows):
            talks = [rows[i : i + 4] for i in (0, 4, 8)]
        elif len(rows) == 3 and all(isinstance(t, list) and t and isinstance(t[0], list) for t in rows):
            talks = rows
    talks = [t[:4] for t in talks if len(t) >= 4 and all(isinstance(r, list) and len(r) == 2 and all(isinstance(x, str) for x in r) for r in t[:4])]
    if not talks:
        return []
    said = ["".join(re.findall("[一-鿿]", "".join(r[0] for r in t))) for t in talks]
    rest = {k: v for k, v in data.items() if k not in (*MORE, "dialogs", "english", "words")}
    out = []
    for i, talk in enumerate(talks):
        one = rest | {"dialogs": talk}
        if isinstance(listed := data.get("words"), list):
            # A word that only another talk says is no word of this lesson. One that nobody says is meant for the next talk.
            here = lambda w, i=i: w in said[i] or not any(w in x for x in said)  # noqa: E731
            one["words"] = [w for w in listed if not (isinstance(w, list) and w and isinstance(w[0], str)) or here(w[0])]
        out.append(one)
    return sorted(out, key=lambda one: -lively(one["dialogs"]))


def pick(data, s, api, rehearse):
    """The liveliest talk that is accepted as it stands, else the one of which most lines are.

    rehearse(answer, copy of the lesson) tries it out and tells whether the talk is accepted and how much of it is kept."""
    found = options(data)
    if len(found) < 2:
        return found[0] if found else data
    measured, best = dict(api.measurements), None
    for one in found:
        try:
            ok, kept = rehearse(deepcopy(one), deepcopy(s))
        except (ValueError, KeyError, TypeError, IndexError):
            ok, kept = False, -1
        api.measurements = dict(measured)
        if ok:
            return one
        if best is None or kept > best[0]:
            best = kept, one
    return best[1]
