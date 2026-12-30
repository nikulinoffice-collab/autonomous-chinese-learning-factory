"""The owner's book between the two talks of every HSK 1 lesson (his decision, December 30; he approved the trial video).

The lesson is planned and checked as before. Only then the advert takes its place in the finished timeline, so the reports
of the lesson, its length and its exercises know nothing about it. The pictures in ad/ are made by tools/build_ad.py.
"""

import math
from functools import lru_cache
from pathlib import Path
from types import SimpleNamespace

from PIL import Image, ImageDraw

from . import art, course_map, order
from .lesson_v2 import Line

STYLE = "advert"
SECTION = "Our book"
PRICE = "€9.99"
# The last lines rest longer: the link stays on the screen. Rests are in tenths of a second.
LINES = (
    Line("Want to practice more?", STYLE),
    Line("Get our 308-page HSK 1 book,", STYLE, speaker="luna"),
    Line("plus audio, word cards, a workbook and Anki cards.", STYLE, speaker="luna"),
    Line("Based on official HSK 3.0 sources.", STYLE, speaker="luna"),
    Line("The link is in the description.", STYLE),
)
RESTS = (2, 3, 2, 2, 9)
# The word that lights each part of the purchase. The book itself was named a line before.
SPOKEN = (None, "audio,", "word", "workbook", "Anki")
SHEETS = 4


def belongs(n, plan):
    """HSK 1 only: the book follows these lessons. Lessons of the models and released ones keep their old order."""
    return n <= course_map.sizes()[0] * course_map.DAYS and order.of(plan) is order.TALKS


def place(events, sizes):
    """The same lesson with the advert before the second talk. sizes: tenths of a second of each recording."""
    chapter = order.TALKS.talks[1]
    cut = next(k for k, e in enumerate(events) if e[3] == chapter)
    at, rows = events[cut][0], []
    for line, size, rest in zip(LINES, sizes, RESTS, strict=True):
        rows.append((at, at + size, at + size + rest, chapter - 1, line))
        at += size + rest
    more = at - events[cut][0]
    return [*events[:cut], *rows, *((s + more, t + more, e + more, i, x) for s, t, e, i, x in events[cut:])]


def length(rows):
    """Seconds of the advert in script.json, and where it starts."""
    own = [x for x in rows if x.get("direction") == STYLE]
    return (own[0]["start"], own[-1]["speech_end"] + own[-1]["pause"] - own[0]["start"]) if own else (0, 0)


@lru_cache(20)
def picture(name):
    return Image.open(Path(__file__).with_name("ad") / f"{name}.png").copy()


def header(im):
    d = ImageDraw.Draw(im)
    art.logo(d, 51, 27)
    art.label(d, (124, 49), "Mandarin Minutes", 30, art.INK, "lm")
    art.label(d, (1226, 49), "OUR BOOK    /    HSK 1 in 15 Weeks", 26, art.INK, "rm", 730)
    return d


@lru_cache(1)
def opening():
    """The question stands on the usual card, next to Alex and Mia at school."""
    im = Image.new("RGB", (1280, 720), art.PAPER)
    d = header(im)
    im.paste(art.scene("school"), (768, 103), mask=art.mask())
    d.rounded_rectangle((49, 109, 739, 650), 40, "#EADCC3")
    d.rounded_rectangle((49, 103, 739, 643), 40, art.WHITE)
    return im


@lru_cache(1)
def wide():
    im = Image.new("RGB", (1280, 720), art.PAPER)
    d = header(im)
    d.rounded_rectangle((49, 109, 1228, 650), 40, "#EADCC3")
    d.rounded_rectangle((49, 103, 1228, 643), 40, art.WHITE)
    return im


@lru_cache(1)
def card():
    m = Image.new("L", (1280, 720))
    ImageDraw.Draw(m).rounded_rectangle((49, 103, 1228, 643), 40, 255)
    return m


def desk(d):
    """The books on the desk, whatever the theme of the lesson is."""
    d.rounded_rectangle((768, 586, 1227, 644), 26, "#D08657")
    art.pill(d, 768, 582, 459, 19, "#FFCF8F")
    for j, c in enumerate((art.INK, art.GOLD, art.CORAL)):
        art.pill(d, 809 + 8 * (j % 2), 568 - j * 18, 111, 18, c)
        art.pill(d, 822 + 8 * (j % 2), 573 - j * 18, 91, 7, art.WHITE)


def ease(t, start, length=0.36, back=0.0):
    q = min(1, max(0, (t - start) / length)) - 1
    return 1 + (back + 1) * q**3 + back * q**2


def put(im, tile, x, y, p):
    m = Image.new("L", tile.size)
    ImageDraw.Draw(m).rounded_rectangle((0, 0, tile.width - 1, tile.height - 1), 18, round(255 * p))
    im.paste(tile, (x, y + round((1 - p) * 26)), m)


def cues(rows, aligned):
    """When everything happens, in seconds from the beginning of the advert. aligned: loudness and word borders of each line."""
    zero = rows[0][0]
    s = [(row[0] - zero) / 10 for row in rows]
    words, edges = LINES[2].text.split(), aligned[2][1]
    lit = [w and s[2] + edges[words.index(w)] / 100 for w in SPOKEN]
    return SimpleNamespace(
        book=s[1] - 0.12, items=s[2] - 0.1, sources=s[3] - 0.05, price=(rows[3][1] - zero) / 10 - 0.35, link=s[4] - 0.05, lit=lit
    )


def question(rms, edges, t, blink):
    """t: seconds from the first word."""
    from bisect import bisect_right

    im = opening().copy()
    k = bisect_right(edges, t * 100) - 1
    part = rms[int(t * 100) :][:9]
    mouth = min(3, round(part.mean() / 1250)) if len(part) else 0
    art.place(im, False, 902, 609, 255, mouth, blink)
    art.place(im, True, 1106, 606, 238, happy=True)
    d = ImageDraw.Draw(im)
    desk(d)
    art.pill(d, 886, 123, 224, 51, art.INK)
    art.label(d, (998, 146), "ALEX", 24, art.WHITE)
    art.karaoke(d, LINES[0].text, k if k < len(edges) - 1 else -1)
    return im


def pages(im, at, t):
    """The cover and four cuttings from the book. They leave to the left when the parts of the purchase come."""
    gone = round(1250 * max(0, (t - at.items) / 0.4) ** 2)
    layer, book = im.copy(), picture("book")
    layer.paste(book, (round(-330 + 412 * ease(t, at.book, 0.45, 0.9)) - gone, 150), book)
    for j in range(SHEETS):
        p = ease(t, at.book + 0.35 + j * 0.2, 0.3)
        if p > 0:
            put(layer, picture(f"page{j}"), 418 + (j % 2) * 398 - gone, 126 + (j // 2) * 252, p)
    im.paste(layer, (0, 0), card())


def sources(im, p):
    slab = im.copy()
    d, y = ImageDraw.Draw(slab), 488 + round((1 - p) * 26)
    d.rounded_rectangle((71, y, 1207, y + 86), 20, "#DDF6EC")
    art.dot(d, 122, y + 43, 26, art.TEAL)
    d.line([(110, y + 44), (119, y + 53), (135, y + 34)], art.WHITE, 6, joint="curve")
    art.label(d, (168, y + 28), "Based on official HSK 3.0 sources", 36, art.INK, "lm", 1000)
    # The organisers of the exam did not approve the book, and nobody should think so.
    art.label(d, (168, y + 64), "Syllabus and sample test from chinesetest.cn. Independent publication.", 23, "#46566B", "lm", 1000)
    return Image.blend(im, slab, p)


def link(d, t):
    p = ease(t, 0, 0.4, 0.7)
    top = round(720 - 118 * p)
    d.rounded_rectangle((49, top, 1228, top + 94), 34, art.CORAL)
    # Drawn directly: while the bar slides in, its text is partly below the edge of the picture.
    d.text((638, top + 45), "Link in the description", font=art.font(48), anchor="mm", fill=art.WHITE)
    y = top + 45 + 7 * math.sin(t * 2 * math.pi * 1.25)
    for x in (250, 1026):
        d.rounded_rectangle((x - 7, y - 30, x + 7, y + 8), 6, art.WHITE)
        d.polygon([(x - 24, y + 2), (x + 24, y + 2), (x, y + 31)], art.WHITE)


def frame(at, aligned, t):
    """The screen t seconds after the beginning."""
    from .motion import transition

    if t < at.book:
        return question(*aligned[0], t, 1.0 <= t < 1.13)
    im = wide().copy()
    if t < at.book + 0.48:
        im = transition(question(*aligned[0], at.book, False), im, min(12, (t - at.book) * 25 + 1), 12, 0)
    if t < at.items + 0.4:
        pages(im, at, t)
    if t > at.items + 0.38:
        art.label(ImageDraw.Draw(im), (76, 152), "What you get", 44, art.INK, "lm", 520)
        for j, start in enumerate(at.lit):
            until = min([start + 0.8, *(x - 0.05 for x in at.lit[j + 1 : j + 2])]) if start else 0
            p = ease(t, at.items + 0.38 + j * 0.07, 0.28)
            if p > 0:
                put(im, picture(f"part{j}{'-lit' if start and start - 0.05 <= t < until else ''}"), 71 + j * 230, 190, p)
    p = ease(t, at.sources, 0.35)
    if p > 0:
        im = sources(im, p)
    d = ImageDraw.Draw(im)
    p = ease(t, at.price, 0.35, 1.6)
    if p > 0.05:
        art.pill(d, 1112 - 95 * p, 152 - 31 * p, 190 * p, 62 * p, art.GOLD)
        art.label(d, (1112, 150), PRICE, max(19, round(40 * p)), art.INK)
    if t >= at.link:
        link(d, t - at.link)
    return im


def shots(rows, clips, fps, step):
    """Every step-th picture of the advert with its tick on the timeline of the whole video."""
    from .motion import alignment

    aligned = [alignment(data, row[4]) for data, row in zip(clips, rows, strict=True)]
    at, first, last = cues(rows, aligned), rows[0][0] * fps // 10, rows[-1][2] * fps // 10
    for tick in range(first, last, step):
        yield tick, frame(at, aligned, (tick - first) / fps)
