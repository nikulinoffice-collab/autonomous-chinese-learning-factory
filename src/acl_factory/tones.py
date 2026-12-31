MARKS = ("āēīōūǖ", "áéíóúǘ", "ǎěǐǒǔǚ", "àèìòùǜ")


CURLED = "r"  # how 儿 is written when it only bends the syllable before it: nǚ hái r


def tone(s):
    return next((i for i, m in enumerate(MARKS, 1) if set(s) & set(m)), 0)


def pronounced(py, z=""):
    """The tones the voice needs. The reading already carries the spoken tone of 一.

    Pass the characters: bù is also 步 and 部, and only 不 rises before a falling tone.
    """
    syllables = py.split()
    if CURLED in syllables:
        # 差点儿走: the curl is no syllable, so the tones on both sides of it meet.
        kept = [i for i, s in enumerate(syllables) if s != CURLED]
        z = "".join(z[i] for i in kept) if len(z) == len(syllables) else ""
        tones = iter(pronounced(" ".join(syllables[i] for i in kept), z))
        return [5 if s == CURLED else next(tones) for s in syllables]
    if len(z) == len(syllables) and any(a == "一" and b == "yī" for a, b in zip(z, syllables)):
        # Early lessons stored yī qǐ and left the change to this function. Dates and ordinals keep yī.
        from .agents import today

        now = today(z, py).split()
        syllables = [new if a == "一" and old == "yī" else old for a, old, new in zip(z, syllables, now, strict=True)]
    tones = [tone(s) or 5 for s in syllables]
    base = tuple(tones)
    for i in range(len(tones) - 1):
        # A standalone syllable before a tight two-syllable unit (我 | 可以).
        # Leave ambiguous runs and 2+1 groups alone.
        if (base[i:i+3] == (3, 3, 3) and (not i or base[i-1] != 3)
                and base[i+3:i+4] != (3,) and z[i:i+3] in
                {"我可以", "你可以", "也可以", "你几点", "很友好", "很委婉", "我很好", "也很好"}):
            continue
        if tones[i] == tones[i + 1] == 3:
            tones[i] = 2
        if syllables[i] == "bù" and tones[i + 1] == 4 and z[i : i + 1] in ("", "不"):
            tones[i] = 2
    return tones
