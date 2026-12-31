"""Small steps from a character to a sentence in written lessons (owner's decision, December 25):
every character of a new word is heard on its own, in the order of the talk, names are introduced where they are first met,
and a beginner says a short piece before the whole sentence. The pieces are cut from the approved lines, nothing is written here."""

import re

from .curriculum import Phrase
from .punctuation import clauses, shown
from .starter import NAMES
from .tones import CURLED

# How a line of this kind is said: a character and a short piece once, a name and a step with time to repeat.
STYLES = ("part", "step", "name")
# The lesson where a name is heard for the first time.
MEET = {1: ("王芳", "李明"), 2: ("安娜",), 3: ("汤姆",)}
# Verbs that anybody can finish in his own way.
OPEN = {"叫", "很", "是", "爱", "喜欢", "想", "会", "去", "有"}
MOST = 6  # steps of a lesson for beginners: more of them would make it longer than a quarter of an hour
# Alone these two never change their tone.
ALONE = {"一": "yī", "不": "bù"}


def words(z):
    """The words of a line. A name stays whole."""
    from .course_map import words as cut

    return [w for part in re.split("(" + "|".join(NAMES) + ")", z) if part for w in ([part] if part in NAMES else cut(part))]


def characters(p):
    """Each character of a word with its own sound: 什, 么. A doubled one is heard once."""
    if len(p.hanzi) < 2:
        return ()
    sounds, row = {}, []
    for c, s in zip(p.hanzi, p.pinyin.split(), strict=True):
        if s == CURLED and row:
            # 儿 has no sound of its own in 女孩儿, so 孩儿 is heard as one syllable.
            row[-1] = (row[-1][0] + c, f"{row[-1][1]} {s}")
        else:
            row.append((c, s))
    for c, s in row:
        sounds.setdefault(c, ALONE.get(c, s))
    return tuple(Phrase(c, s, f"{p.hanzi} · {p.gloss.rstrip('.!?')}") for c, s in sounds.items())


def piece(p, z, gloss):
    """A part of an approved line with the reading it has there."""
    at = p.hanzi.index(z)
    return Phrase(z, " ".join(p.pinyin.split()[at : at + len(z)]), gloss)


def pieces(p):
    """The clauses of a line, without marks."""
    return [part for part, _ in clauses(shown(p))]


def light(p):
    from .tones import tone

    return len(p.hanzi) == 1 and not tone(p.pinyin)


def beside(p, sentences):
    """你呢 for 呢, 休息吧 for 吧: a light word is hardly heard alone."""
    for s in sentences:
        for part in pieces(s):
            if p.hanzi in part and len(part) > 1:
                if len(part) <= 4:
                    return piece(s, part, p.gloss)
                row = words(part)
                if p.hanzi in row[1:]:
                    k = row.index(p.hanzi, 1)
                    return piece(s, row[k - 1] + p.hanzi, p.gloss)
    return None


def longest(scene, count):
    """Later lessons have longer lines and less time: only the longest ones get a step."""
    return sorted(scene, key=lambda p: -len(p.hanzi))[:count]


def half(p):
    """One step before a long line: its longest clause, or the second half when it has no comma."""
    part = max(pieces(p), key=len)
    if part == p.hanzi or len(part) > 9:
        row = words(part)
        while len(row) > 2 and len("".join(row[1:])) * 2 >= len(part):
            row = row[1:]
        part = "".join(row)
    return [piece(p, part, f'from "{p.gloss}"')] if 1 < len(part) < len(p.hanzi) else []


def build(p, said):
    """叫什么, then 你叫什么: what is said before 你好，你叫什么？ said: steps of this lesson, none comes twice."""
    part = max(pieces(p), key=len)
    row, out = words(part), []
    if len(row) >= 3:
        out.append("".join(row[-2:]))
    if len(row) >= 2 and part != p.hanzi:
        out.append(part)
    out = [z for z in out if z not in said and len(z) > 1]
    out = out[: max(0, MOST - len(said))]
    said.update(out)
    # The quotation mark at the end keeps punctuation.marked from cutting the piece like a whole sentence.
    return [piece(p, z, f'from "{p.gloss}"') for z in out]


def hint(question, talk):
    """What the learner can lean on: 我叫 ___. It is cut from the answer in the talk."""
    k = talk.index(question)
    for line in (question, *talk[k + 1 : k + 2]):
        for part in pieces(line):
            row = words(part)
            if row[0] == "我" and len(row) == 3 and row[1] in OPEN:
                return f"You: 我{row[1]} ___"
    return "You: 我 ___"


def place(z, sentence, others=()):
    """Where the word stands. 动物 is not met inside 动物园 when the lesson teaches both."""
    longer = [w for w in others if z in w and z != w]
    bare = sentence
    for w in longer:
        bare = bare.replace(w, "·" * len(w))
    return bare.index(z) if z in bare else sentence.index(z)


def belongs(p, lines):
    """Only what the approved lines say may be heard, with the reading it has there."""
    if p.hanzi in NAMES or p.pinyin == ALONE.get(p.hanzi):
        return any(p.hanzi in x.hanzi for x in lines)
    row = p.pinyin.split()
    for x in lines:
        said = x.pinyin.split()
        if any(x.hanzi[k : k + len(row)] == p.hanzi and said[k : k + len(row)] == row for k in range(len(x.hanzi))):
            return True
    return False


def recording(x):
    """The name of a recording. 生 is light in 学生 and full in 医生, so a piece carries its reading."""
    return f"{x.text}/{x.phrase.pinyin}" if x.phrase and getattr(x, "style", "") in STYLES else x.text
