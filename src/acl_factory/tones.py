MARKS = ("āēīōūǖ", "áéíóúǘ", "ǎěǐǒǔǚ", "àèìòùǜ")


def tone(s):
    return next((i for i, m in enumerate(MARKS, 1) if set(s) & set(m)), 0)


# Readings already carry the spoken tone of yi. A first tone that is left belongs to a
# number, a date or a fixed word: shí yī diǎn, dì yī gè, yī yuè.
COUNTED_BEFORE = {"shí", "dì", "qī", "zhōu", "bài", "bǎi", "qiān", "líng", "tǒng", "wéi", "wàn", "zhuān", "dān"}
COUNTED_AFTER = {"yuè", "hào", "rì", "èr", "sān", "sì", "wǔ", "liù", "qī", "bā", "jiǔ", "shí"}


def pronounced(py):
    syllables = py.split()
    tones = [tone(s) or 5 for s in syllables]
    for i in range(len(tones) - 1):
        if tones[i] == tones[i + 1] == 3:
            tones[i] = 2
        if syllables[i] == "bù" and tones[i + 1] == 4:
            tones[i] = 2
        if (
            syllables[i] == "yī"
            and tones[i + 1] != 5
            and syllables[i + 1] not in COUNTED_AFTER
            and not (i and syllables[i - 1] in COUNTED_BEFORE)
        ):
            tones[i] = 2 if tones[i + 1] == 4 else 4
    return tones
