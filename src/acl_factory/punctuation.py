"""Commas and end marks for the voice and the screen.

The factory compares phrases by their characters alone, so a phrase is stored without
marks. They are put back here from the checked translation: "Hello! How are you?" shows
that 你好你好吗 is two clauses and a question. Without a sure match nothing is added.
"""

import re
from functools import lru_cache

from .starter import NAMES

END = {"?": "？", "!": "！", ".": "。"}
# 好的, 是的 stand alone before anything that can start a clause.
STARTS = re.compile("[我你您他她它这那谢不没请很有再也都今明现]|" + "|".join(NAMES))
# 不, 是, 有, 对 also begin ordinary sentences, and a wrong comma turns 不是我的 (not mine)
# into 不是，我的 (no, mine). They are cut off only before a set phrase, or when the Chinese
# and the English go on with the same subject.
SURE = {"": "谢谢|没问题|没关系|再见|不客气|对不起", "好": "那|请", "对": "很"}
SUBJECTS = {
    "我们": "we|let", "你们": "you", "他们": "they", "她们": "they", "这是": "this|it", "那是": "that|it",
    "我": "i", "你": "you", "您": "you", "他": "he", "她": "she", "它": "it",
    **{zh: en.lower() for zh, en in NAMES.items()},
}
YES = "yes|yeah|yep|right|correct|that's right"
FINE = "ok|okay|good|great|sure|fine|all right|alright|yes|no problem"
# Chinese opening, the English clause that must stand first, and what must follow it.
OPENERS = sorted(
    (
        ("你好吗", "how are you", False), ("你好", "hello|hi|hey", False), ("您好", "hello|hi", False),
        ("你们好", "hello|hi|hello everyone|hi everyone", False), ("早上好", "good morning|morning", False),
        ("晚上好", "good evening", False), ("谢谢", "thanks|thank you", False), ("谢谢你", "thanks|thank you", False),
        ("对不起", "sorry|i'm sorry|excuse me", False), ("不好意思", "sorry|excuse me", False),
        ("没关系", "no problem|it's ok|it's okay|that's ok|that's okay|never mind|it's all right", False),
        ("不客气", "you're welcome|no problem", False), ("再见", "bye|goodbye", False),
        ("好的", FINE, STARTS.match), ("好啊", FINE, STARTS.match), ("是的", YES, STARTS.match),
        ("好", FINE, True), ("可以", FINE, True), ("行", FINE, True), ("是", YES, True), ("对", YES, True),
        ("有", "yes|i do|yes i do", True), ("不", "no|nope", True), ("不是", "no|nope", True), ("没有", "no|nope", True),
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
LINKS = (("但是", r"\b(?:but|however)\b"), ("可是", r"\b(?:but|however)\b"), ("所以", r"\bso\b"))


def same(clause, options):
    return re.fullmatch(f"(?:{options})(?: (?:so|very) much)?", clause) is not None


def alone(start, rest, english):
    """True when the short answer is a clause of its own: 不，我不忙 but 不是我的."""
    if re.match("|".join(filter(None, (SURE[""], SURE.get(start)))), rest):
        return True
    if start in ("不是", "没有") and re.search(r"\b(?:not|no|never)\b|n't\b", english):
        return False
    subject = next((zh for zh in SUBJECTS if rest.startswith(zh)), None)
    return bool(
        subject
        and re.match(f"(?:{SUBJECTS[subject]})\\b", english)
        and rest[len(subject):]
        and rest[len(subject)] not in "的们"
    )


@lru_cache(4096)
def marked(z, gloss):
    """你好你好吗, "Hello! How are you?" gives 你好，你好吗？ A word or a label stays bare."""
    gloss = gloss.strip().replace("’", "'")
    if not gloss or gloss[-1] not in END:
        return z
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
            if z.startswith(whole) and len(rest) > 1 and same(clause.removesuffix(" " + hello) if hello else clause, options) and (
                not follow or (alone(start, rest, said[1][0]) if follow is True else follow(rest))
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
        end = next((e for e, options in (*ENDINGS, *((zh, en) for en, zh in names.items())) if z.endswith(e) and z != e and same(clause, options)), None)
        if not end:
            break
        z, back = z[: -len(end)], "，" + end + back
        said.pop()
    for word, english in LINKS:
        if z.find(word) > 0 and re.search(english, gloss.lower()):
            z = z.replace(word, "，" + word, 1)
    return front + z + back + END[gloss[-1]]


def clauses(text):
    """[(characters, the mark after them)]"""
    return [(z, mark or "。") for z, mark in re.findall("([一-鿿]+)([，？！。]?)", text)]


def beside(z, gloss):
    """The mark after each character, or an empty string."""
    text = marked(z, gloss)
    if text == z:
        return [""] * len(z)
    return [m for part, mark in clauses(text) for m in [""] * (len(part) - 1) + [mark]]


def voiced(z, gloss, pinyin):
    """不，谢谢: a pause stops 不 from rising before a falling tone."""
    syllables, at = pinyin.split(), 0
    if len(syllables) == len(z):
        for part, _ in clauses(marked(z, gloss)):
            at += len(part)
            if z[at - 1] == "不" and syllables[at - 1] == "bú":
                syllables[at - 1] = "bù"
    return " ".join(syllables)
