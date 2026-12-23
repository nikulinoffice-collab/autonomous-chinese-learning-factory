MARKS = ("āēīōūǖ", "áéíóúǘ", "ǎěǐǒǔǚ", "àèìòùǜ")


def tone(s):
    return next((i for i, m in enumerate(MARKS, 1) if set(s) & set(m)), 0)


def pronounced(py, z=""):
    """The tones the voice needs. The reading already carries the spoken tone of 一.

    Pass the characters: bù is also 步 and 部, and only 不 rises before a falling tone.
    """
    syllables = py.split()
    if len(z) == len(syllables) and any(a == "一" and b == "yī" for a, b in zip(z, syllables)):
        # Early lessons stored yī qǐ and left the change to this function. Dates and ordinals keep yī.
        from .agents import today

        now = today(z, py).split()
        syllables = [new if a == "一" and old == "yī" else old for a, old, new in zip(z, syllables, now, strict=True)]
    tones = [tone(s) or 5 for s in syllables]
    for i in range(len(tones) - 1):
        if tones[i] == tones[i + 1] == 3:
            tones[i] = 2
        if syllables[i] == "bù" and tones[i + 1] == 4 and z[i : i + 1] in ("", "不"):
            tones[i] = 2
    return tones
