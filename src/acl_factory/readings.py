"""Readings that depend on the neighbours of a character.

pypinyin looks up words. Outside its word list it falls back to one default reading, so
hěn cháng became hěn zhǎng and shí yī diǎn became shí yì diǎn. The word list always wins:
most rules only touch a character that stands outside every listed word. Leave a reading
alone when the context is unclear.
"""

import re
from functools import lru_cache

FALLING = set("àèìòùǜ")
VERBS = "说走跑做写学唱吃睡长来过玩画讲读开打起穿听看考住"
NEXT = "去来走学工上下吃喝买做写看说回起睡练等找打带给想多早快把先问帮坐开休准复"
# (pattern, sound): the last matched character gets the sound.
ALONE = [
    (re.compile(pattern), sound)
    for pattern, sound in (
        # Length is cháng, growth and looks are zhǎng.
        ("长(?![大高胖得出满辈成]|什么|这么|那么|这样|那样)", "cháng"),
        ("长(?=[大高胖得出满辈成]|什么|这么|那么|这样|那样)", "zhǎng"),
        # Have to: a person, then 得, then a verb.
        ("(?<=[我你您他她它们谁都也就还])得(?![到了分出病第奖]|$)", "děi"),
        (f"(?<![{VERBS}])得(?=[{NEXT}])", "děi"),
        # How well it is done.
        (f"(?<=[{VERBS}])得(?=.)", "de"),
        # An adverb: a doubled word or a manner word before 地.
        (r"(.)\1地(?![方铁图上下点址球区])", "de"),
        ("(?:高兴|开心|认真|安静|努力|仔细|小心|快乐|轻松|大声|小声|生气|着急|热情)地", "de"),
        ("(?<![请宗佛指])教(?![室师育学授材练堂导]|科书)", "jiāo"),
        ("[两几这那每三四五六七八九十]只(?![是有要能会想好])", "zhī"),
    )
]
ALWAYS = [
    (re.compile(pattern), sound)
    for pattern, sound in (
        ("[觉记值懂认舍省晓显]得", "de"),
        ("[去吃来学喝见听说买做用住写读坐玩看](?:过)(?![去来年程头])", "guo"),
        ("(?<![士卿])大(?=夫(?!人))", "dài"),
        ("(?<![士卿])大夫(?!人)", "fu"),
    )
]
# 一 keeps its first tone in ordinals, dates, long numbers and a few fixed words.
# After 周 or 期 it is Monday, unless it starts a word of its own: once a week, together.
MONDAY = re.compile("(?<=[周期])一(?!次|直|定|共|样|遍|些|起(?!床)|下(?![午班]))")
COUNTED = re.compile(
    "(?<=[第十拜百千零〇统唯万专单])一(?![些样定])|一(?=[月号日二三四五六七八九十])"
)


@lru_cache(1)
def listed():
    from pypinyin.phrases_dict import phrases_dict

    return phrases_dict


def outside(z):
    """Positions that no listed word covers, taking the longest word first."""
    table, free, i = listed(), set(), 0
    while i < len(z):
        size = next((k for k in range(min(5, len(z) - i), 1, -1) if z[i : i + k] in table), 1)
        if size == 1:
            free.add(i)
        i += size
    return free


def one(z, i, following):
    # Look, have a look: V一V. In 一个一个 the second 一 is a number again.
    if 0 < i < len(z) - 1 and z[i - 1] == z[i + 1] and z[max(0, i - 2)] != "一":
        return "yi"
    if MONDAY.match(z, i) or COUNTED.match(z, i) or not following:
        return "yī"
    # A light 个 is still a falling tone for the syllable before it.
    falling = z[i + 1] == "个" or set(following) & FALLING
    return "yí" if falling else "yì"


def adjust(z, syllables):
    out, free = list(syllables), outside(z)
    for rules, anywhere in ((ALONE, False), (ALWAYS, True)):
        for pattern, sound in rules:
            for m in pattern.finditer(z):
                if anywhere or m.end() - 1 in free:
                    out[m.end() - 1] = sound
    for i, ch in enumerate(z):
        if ch == "一":
            out[i] = one(z, i, out[i + 1] if i + 1 < len(z) else "")
    return out
