MARKS = ("āēīōūǖ", "áéíóúǘ", "ǎěǐǒǔǚ", "àèìòùǜ")


def tone(s):
    return next((i for i, m in enumerate(MARKS, 1) if set(s) & set(m)), 0)


def pronounced(py, z=""):
    """The tones the voice needs. The reading already carries the spoken tone of 一.

    Pass the characters: bù is also 步 and 部, and only 不 rises before a falling tone.
    """
    syllables = py.split()
    tones = [tone(s) or 5 for s in syllables]
    for i in range(len(tones) - 1):
        if tones[i] == tones[i + 1] == 3:
            tones[i] = 2
        if syllables[i] == "bù" and tones[i + 1] == 4 and z[i : i + 1] in ("", "不"):
            tones[i] = 2
    return tones
