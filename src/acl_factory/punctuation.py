"""Commas and end marks for the voice and the screen.

The factory compares phrases by their characters alone, so a phrase is stored without
marks. The writer's own pauses are kept beside the script, shown to the reviewer and
sealed by the approval. English cannot tell where Chinese pauses: 不是我的 is "not mine"
and 不是，我的 is "no, mine". So without the writer's marks only greetings, 你呢, 但是 and
the like get a comma, and every other sentence gets nothing but its end mark.
"""

import re
from functools import lru_cache

from .starter import NAMES

END = {"?": "？", "!": "！", ".": "。"}
SAME = str.maketrans({",": "，", "、": "，", ";": "，", "；": "，", "?": "？", "!": "！", ".": "。", " ": None})
PAUSED = re.compile("[一-鿿]+(?:[，？！。][一-鿿]+){1,2}")
LOOSE = re.compile("[，？！。][吗呢吧的了们]|[叫也很]，")  # nothing starts with these, and nobody pauses after those
# Before these 好的, 是的 stand alone. 好 and 不 also begin words (好吃, 不忙), but never with 我.
STARTS = "[我你您他她它这那谢不没请很有再也都今明现]|" + "|".join(NAMES)
YES = "yes|yeah|yep|right|correct|that's right"
FINE = "ok|okay|good|great|sure|fine|all right|alright|yes|no problem"
# Chinese opening, the English clause that must stand first, and what must follow in Chinese.
OPENERS = sorted(
    (
        ("你好吗", "how are you", ""), ("你好", "hello|hi|hey", ""), ("您好", "hello|hi", ""),
        ("你们好", "hello|hi|hello everyone|hi everyone", ""), ("早上好", "good morning|morning", ""),
        ("晚上好", "good evening", ""), ("对不起", "sorry|i'm sorry|excuse me", ""),
        ("不好意思", "sorry|excuse me", ""), ("不客气", "you're welcome|no problem", ""),
        ("没关系", "no problem|it's ok|it's okay|that's ok|that's okay|never mind|it's all right", ""),
        ("再见", "bye|goodbye", ""), ("好的", FINE, STARTS), ("好啊", FINE, STARTS), ("是的", YES, STARTS),
        ("好", FINE, "我|没问题"), ("不", "no|nope", "我"),
    ),
    key=lambda row: -len(row[0]),
)
ENDINGS = (
    ("谢谢你", "thanks|thank you"), ("谢谢", "thanks|thank you"), ("再见", "bye|goodbye|see you"),
    ("你好吗", "how are you"), ("你呢", "and you|what about you|how about you"),
    ("您呢", "and you|what about you|how about you"), ("他呢", "and him|what about him|how about him"),
    ("她呢", "and her|what about her|how about her"), ("好吗", "ok|okay|all right|alright"),
    ("对吗", "right|is that right|correct"),
)
# 谢谢你，李明 speaks to him, 这是我朋友李明 names him.
CALLING = re.compile("(?:谢谢你?|再见|你好吗?|早上好|晚上好|对不起|不客气|没关系)$")
LINKS = (("但是", r"\b(?:but|however)\b"), ("可是", r"\b(?:but|however)\b"), ("所以", r"\bso\b"))


def bare(text):
    return "".join(re.findall("[一-鿿]", text))


def authored(raw):
    """The writer's sentence with its inner marks and without the last one, or None."""
    if not isinstance(raw, str):
        return None
    text = raw.translate(SAME).rstrip("，？！。")
    return text if PAUSED.fullmatch(text) and not LOOSE.search(text) else None


def held(state, field):
    """Lines that stay whatever this answer says. A copy of them must not change their pauses."""
    body, rows = state.get("body", {}), []
    if "dialogue_ok" in state:
        start = 4 * state["dialogue_ok"]
        rows += state["pending"]["dialogs"]["dialogs"][start : start + 4]
    for c in state.get("candidates", {}).values():
        rows += c["rows"]
    if field == "examples":
        rows += [*body.get("dialogs", ()), *state.get("slots", {}).get("grammar", {}).get("examples", ())]
    else:
        rows += body.get("examples", ())
    return {bare(r[0]) for r in rows if r}


def keep(state, data):
    """Remember where the writer pauses, before the rows are cut down to characters.

    Only rewritten rows come back, so a row without a pause takes an old, refused one away.
    """
    for field in ("dialogs", "examples"):
        rows = data.get(field)
        done = held(state, field)
        for row in rows if isinstance(rows, list) else ():
            if isinstance(row, list) and row and isinstance(row[0], str):
                text, z = authored(row[0]), bare(row[0])
                if z in done:
                    continue
                done.add(z)  # of two equal lines the first one is taken
                if text:
                    state.setdefault("marks", {})[z] = text
                else:
                    state.get("marks", {}).pop(z, None)


def dressed(rows, marks):
    """Rows for the reviewer: a wrong pause is a mistake like a wrong word."""
    return [[(marks or {}).get(z, z), g] for z, g in rows]


def same(clause, options):
    return re.fullmatch(f"(?:{options})(?: (?:so|very) much)?", clause) is not None


@lru_cache(4096)
def marked(z, gloss, author=""):
    """你好你好吗, "Hello! How are you?" gives 你好，你好吗？ A word or a label stays bare."""
    gloss = gloss.strip().replace("’", "'")
    if not gloss or gloss[-1] not in END:
        return z
    if author and bare(author) == z and authored(author):
        return authored(author) + END[gloss[-1]]
    parts = re.findall(r"([^,.!?]+)([,.!?]*)", gloss)
    said = [(text.strip().lower(), "？" if "?" in mark else "，") for text, mark in parts if text.strip()]
    names = {en.lower(): zh for zh, en in NAMES.items()}
    front, back = "", ""
    while len(said) > 1:
        clause, mark = said[0]
        hello = next((en for en in names if clause.endswith(" " + en)), None)
        for start, options, follow in OPENERS:
            whole = start + names[hello] if hello else start
            rest = z[len(whole):]
            if z.startswith(whole) and len(rest) > 1 and re.match(follow, rest) and same(
                clause.removesuffix(" " + hello) if hello else clause, options
            ):
                break
        else:
            whole = names.get(clause, "")
            rest = z[len(whole):]
            if not whole or not z.startswith(whole) or not rest:
                break
        front, z = front + whole + mark, rest
        said.pop(0)
    while len(said) > 1:
        clause, _ = said[-1]
        end = next((e for e, options in ENDINGS if z.endswith(e) and z != e and same(clause, options)), None)
        name = names.get(clause, "")
        if not end and name and z.endswith(name) and CALLING.search(z[: -len(name)]):
            end = name
        if not end:
            break
        z, back = z[: -len(end)], "，" + end + back
        said.pop()
    for word, english in LINKS:
        if z.find(word) > 0 and re.search(english, gloss.lower()):
            z = z.replace(word, "，" + word, 1)
    return front + z + back + END[gloss[-1]]


def shown(phrase):
    """What the learner sees and the voice gets."""
    return marked(phrase.hanzi, getattr(phrase, "gloss", ""), getattr(phrase, "author", ""))


def clauses(text):
    """[(characters, the mark after them)]"""
    return [(z, mark or "。") for z, mark in re.findall("([一-鿿]+)([，？！。]?)", text)]


def beside(phrase):
    """The mark after each character, or an empty string."""
    text = shown(phrase)
    if text == phrase.hanzi:
        return [""] * len(text)
    return [m for part, mark in clauses(text) for m in [""] * (len(part) - 1) + [mark]]


# A pause can otherwise create a different word, e.g. 八行 across 八，行不行.
# Keep contextual readings that rely on the translation, e.g. 还 "also" before 给.
KEEP_CONTEXT = {"公司还给她房间", "血和眼睛", "一个上午都在那里", "一个也没有碎", "哪里哪里"}


def voiced(text, pinyin):
    """不，谢谢: a pause stops 不 from rising before a falling tone."""
    syllables, at = pinyin.split(), 0
    parts = clauses(text)
    if len(syllables) == sum(len(part) for part, _ in parts):
        from .readings import read

        automatic = len(parts) > 1 and read("".join(z for z, _ in parts)) == syllables
        for part, _ in parts:
            if automatic and part not in KEEP_CONTEXT:
                syllables[at:at + len(part)] = read(part)
                if part == "行不行":
                    syllables[at + 1] = "bu"
            at += len(part)
            if part[-1] == "不" and syllables[at - 1] == "bú":
                syllables[at - 1] = "bù"
    return " ".join(syllables)
