"""Plan all chapter lengths in tenths of a second, without retiming speech."""

from .lesson_v2 import ENDS

TARGET = tuple(10 * (b - a) for a, b in zip((0, *ENDS[:-1]), ENDS, strict=True))
TOTAL = sum(TARGET)
# Preserve the opening and final length. Prefer allocating spare time to practice.
MARGIN = tuple(0 if i == 0 else min(150, t // 5) for i, t in enumerate(TARGET))
# A lesson that follows its material: eight to fifteen minutes, only against a mistake in the text.
LEAST, MOST, LONGEST = 4800, 9000, 100
PRIORITY = (4, 5, 7, 8, 9, 6, 2, 10, 3, 1, 11, 0)


class TimingError(ValueError):
    def __init__(self, i, delta, bounds, whole=False):
        kind = "underfill" if delta > 0 else "overflow"
        super().__init__(f"section {kind} {i} {delta}")
        self.report = dict(section=i, delta=delta, bounds=bounds)
        self.section, self.whole = i, whole  # whole: every chapter fits, but not all together


def rewrites(issue):
    """True when no single line can be shortened safely.

    Silence and fixed chapters have no such line. Chapters 5, 6 and 9 would change an
    example, and examples are only proved together with their rule.
    """
    _, kind, section, _ = issue.split()
    return kind == "underfill" or section in ("0", "2", "3", "5", "6", "9")


def limits(line, i, last):
    if line.echo == 1:
        return 6, 10
    if line.gap >= 4:
        return 40, 80
    return (12 if last else 5 if i in (0, 2, 7) else 6), (38 if i in (0, 1, 11) else 30)


def ranges(section, i):
    pairs = [
        limits(line, i, j == len(section) - 1) for j, (line, _) in enumerate(section)
    ]
    speech = sum(d for _, d in section)
    return [speech + sum(v) for v in zip(*pairs, strict=True)]


def allocate(bounds):
    if len(bounds) != len(TARGET):
        raise ValueError("sections")
    low = [max(a, t - m) for (a, b), t, m in zip(bounds, TARGET, MARGIN)]
    high = [min(b, t + m) for (a, b), t, m in zip(bounds, TARGET, MARGIN)]
    lengths = [min(max(t, a), b) for t, a, b in zip(TARGET, low, high)]
    for i, (a, b) in enumerate(zip(low, high)):
        if a > b:
            raise TimingError(
                i, TARGET[i] - (bounds[i][0] if a > TARGET[i] else bounds[i][1]), bounds
            )
    left = TOTAL - sum(lengths)
    direction = 1 if left > 0 else -1
    while left:
        before = left
        for i in PRIORITY:
            if low[i] <= lengths[i] + direction <= high[i]:
                lengths[i] += direction
                left -= direction
                if not left:
                    break
        if before == left:
            i = max(PRIORITY, key=lambda k: direction * (TARGET[k] - lengths[k]))
            raise TimingError(i, left, bounds, True)
    return lengths


def writing(text):
    """Tenths of a second to draw the characters of a word slowly, stroke by stroke."""
    from .art import STROKES

    return max(40, 3 * sum(len(STROKES.get(ch, "strokes")) for ch in text))


def pause(section, j, ink, talk, last):
    """The natural pause after line j, in tenths: time to read, to understand and to say it aloud.
    ink: words are drawn in this chapter. talk: it is heard whole here."""
    line, speech = section[j]
    after = section[j + 1][0] if not last else None
    if line.echo == 1:
        gap = 10
    elif line.style == "part":
        gap = 6
    elif line.gap >= 4:
        if line.phrase and line.hidden:
            gap = 50 + 2 * len(line.text)
        elif line.phrase and ink:
            # The word is drawn while the learner repeats it, then it stays for one second.
            gap = writing(line.text) + 10 - speech
        elif line.phrase:
            gap = 30 + 6 * len(line.text)
        else:
            gap = 35 + 6 * len(after.text) if after and after.phrase else 50
        gap = min(LONGEST, max(45, gap))
        if line.phrase and not ink:
            gap += getattr(line, "extra_rest", 0)
    elif line.phrase:
        # A talk goes on at the pace of a talk. Elsewhere there is more time to read.
        gap = (8 if talk else 15) + len(line.text)
    else:
        gap = 8 if after and after.phrase else min(15, 6 + len(line.text) // 8)
    return gap + (6 if last and line.gap < 4 else 0)


def natural(sections, layout):
    """A lesson written by the map lasts as long as its material needs (owner's decision, December 25). Every line gets its own pause and a chapter lasts as long as they do. Nothing is stretched
    or squeezed. Released lessons and those of the models keep their ten minutes, see plan."""
    events, pos = [], 0
    for i, section in enumerate(sections):
        for j, (line, d) in enumerate(section):
            end = pos + d + pause(section, j, i in layout.words, i in layout.talks, j == len(section) - 1)
            events.append((pos, pos + d, end, i, line))
            pos = end
    if not LEAST <= pos <= MOST:
        lengths = [sum(e - s for s, _, e, k, _ in events if k == i) for i in range(len(TARGET))]
        edge = MOST if pos > MOST else LEAST
        i = max(range(len(TARGET)), key=lambda k: (lengths[k] - TARGET[k]) * (1 if pos > MOST else -1))
        raise TimingError(i, edge - pos, [], True)
    return events


def plan(sections):
    bounds = []
    for i, section in enumerate(sections):
        # Drop only optional narration if the mandatory pauses would not fit.
        while ranges(section, i)[0] > TARGET[i] + MARGIN[i]:
            removable = [
                j
                for j, (line, _) in enumerate(section)
                if line.optional and not line.phrase
            ]
            if not removable:
                break
            section.pop(removable[-1])
        bounds.append(ranges(section, i))
    lengths = allocate(bounds)
    events = []
    pos = 0
    for i, (section, length) in enumerate(zip(sections, lengths, strict=True)):
        spans = [
            limits(l, i, j == len(section) - 1) for j, (l, _) in enumerate(section)
        ]
        gaps = [
            min(b, max(a, round(l.gap * 10))) for (l, _), (a, b) in zip(section, spans)
        ]
        left = length - sum(gaps) - sum(d for _, d in section)
        step = 1 if left > 0 else -1
        while left:
            before = left
            for j, (a, b) in enumerate(spans):
                if a <= gaps[j] + step <= b:
                    gaps[j] += step
                    left -= step
                    if not left:
                        break
            if left == before:
                raise ValueError("pause allocation")
        for (line, d), gap in zip(section, gaps, strict=True):
            events.append((pos, pos + d, pos + d + gap, i, line))
            pos += d + gap
    return events


def evidence(events, loose=False):
    lengths = [0] * len(TARGET)
    cursor = 0
    previous = -1
    for start, stop, end, i, line in events:
        if not (
            0 <= i < len(TARGET)
            and previous <= i <= previous + 1
            and start == cursor
            and start < stop < end
        ):
            raise ValueError("timing sequence")
        if line.echo == 1 and not 5 <= end - stop <= 10:
            raise ValueError("echo timing")
        lengths[i] += end - start
        previous = i
        cursor = end
    if not all(lengths) or not LEAST <= cursor <= MOST if loose else cursor != TOTAL or any(
        abs(v - t) > m for v, t, m in zip(lengths, TARGET, MARGIN)
    ):
        raise ValueError("timing")
    return dict(
        lengths=lengths, delta=[v - t for v, t in zip(lengths, TARGET)], total=cursor
    )
