MARKS = ("āēīōūǖ", "áéíóúǘ", "ǎěǐǒǔǚ", "àèìòùǜ")


def tone(s):
    return next((i for i, m in enumerate(MARKS, 1) if set(s) & set(m)), 0)


def pronounced(py):
    syllables = py.split()
    tones = [tone(s) or 5 for s in syllables]
    for i in range(len(tones) - 1):
        if tones[i] == tones[i + 1] == 3:
            tones[i] = 2
        if syllables[i] == "bù" and tones[i + 1] == 4:
            tones[i] = 2
        if syllables[i] == "yī" and tones[i + 1] != 5:
            tones[i] = 2 if tones[i + 1] == 4 else 4
    return tones
