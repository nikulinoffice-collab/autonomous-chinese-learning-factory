"""Readings that depend on the neighbours of a character.

pypinyin looks up words. Outside its word list it falls back to one default reading, so
hěn cháng became hěn zhǎng and shí yī diǎn became shí yì diǎn. Each rule names the
characters around the one it changes. Leave a reading alone when the context is unclear.
"""

import re

FALLING = set("àèìòùǜ")
VERBS = "说走跑做写学唱吃睡长来过玩画讲读开打起穿听看考住"
RULES = [
    (re.compile(pattern), sound)
    for pattern, sound in (
        # Length is cháng, growth and chiefs are zhǎng.
        ("(?<![校家成生部班市院队会船增助局])长(?![大高胖得出满辈])", "cháng"),
        # Have to: a person, then 得, then a verb.
        ("(?<=[我你您他她它们谁都也就还])得(?![到了分出]|$)", "děi"),
        # How well it is done.
        (f"(?<=[{VERBS}])得(?=.)", "de"),
        # An adverb: a doubled word or a manner word before 地.
        (r"(.)\1地(?![方铁图上下点址球区])", "de"),
        ("(?<=高兴|开心|认真|安静|努力|仔细|小心|快乐|轻松|大声|小声|生气|着急|热情)地", "de"),
        ("(?<![请宗佛指])教(?![室师育学授材练堂导])", "jiāo"),
        ("(?<=[两几这那每三四五六七八九十])只", "zhī"),
        ("(?<=[去吃来学喝见听说买做用住写读坐玩])过(?=$|[吗没了])", "guo"),
        ("大(?=夫)", "dài"),
        ("(?<=大)夫", "fu"),
    )
]
# 一 keeps its first tone in ordinals, dates, long numbers and a few fixed words.
COUNTED = re.compile(
    "(?<=[第十周期拜百千零〇统唯万专单])一(?![些样定])|一(?=[月号日二三四五六七八九十])"
)


def one(z, i, following):
    if 0 < i < len(z) - 1 and z[i - 1] == z[i + 1]:
        return "yi"
    if COUNTED.match(z, i) or not following:
        return "yī"
    # A light 个 is still a falling tone for the syllable before it.
    falling = z[i + 1] == "个" or set(following) & FALLING
    return "yí" if falling else "yì"


def adjust(z, syllables):
    out = list(syllables)
    for pattern, sound in RULES:
        for m in pattern.finditer(z):
            out[m.end() - 1] = sound
    for i, ch in enumerate(z):
        if ch == "一":
            out[i] = one(z, i, out[i + 1] if i + 1 < len(z) else "")
    return out
