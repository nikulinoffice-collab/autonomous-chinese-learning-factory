"""Original Mandarin Minutes artwork. Coordinates are in a 1280 by 720 safe frame."""

import itertools
import json
import math
import os
import re
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from . import order
from .lesson_v2 import TITLES
from .pathway import lesson_at, slot
from .punctuation import beside, clauses, shown
from .tones import pronounced, tone

INK = "#18294A"
PAPER = "#FFF6E5"
WHITE = "#FFFEF9"
CORAL = "#EE503D"
MINT = "#64E2BD"
GOLD = "#FFCE5C"
TEAL = "#006D64"
BLUE = "#315AAB"
TONES = ["#667182", "#C32D43", "#BB5704", "#008058", "#255BBD"]

STROKES = json.loads(Path(__file__).with_name("strokes.json").read_text())
SYL = {}
CURRENT_TITLE = None
CURRENT_THEME = None
GREETING = False
LAYOUT = None  # the order of a written lesson, see order.py
PLAN = ()
KEYS = ()


def register(u):
    global CURRENT_TITLE, CURRENT_THEME, GREETING, LAYOUT, PLAN, KEYS
    LAYOUT = order.of(getattr(u, "plan", None))
    PLAN = order.goals(u) if LAYOUT else ()
    KEYS = order.keys(u) if LAYOUT else ()
    CURRENT_TITLE = u.scene if getattr(u, "plan", None) else None
    CURRENT_THEME = theme_for(u) if CURRENT_TITLE else None
    GREETING = bool(CURRENT_TITLE and GREET.search(CURRENT_TITLE.lower()))
    base.cache_clear()
    SYL.clear()
    SYL.update({p.hanzi: p.pinyin.split() for p in u.approved})
    from .lesson_v2 import rule_phrase

    SYL.update({p.hanzi: p.pinyin.split() for p in order.cues(u)} if LAYOUT else {})
    point = rule_phrase(u)
    if point:
        SYL.setdefault(point.hanzi, point.pinyin.split())
    root = Path(os.environ.get("MANDARIN_ASSETS", "/opt/mandarin"))
    for z in [p.hanzi for p in u.words] + ([p.hanzi for p in u.sentences] if LAYOUT else []):
        for ch in z:
            if ch not in STROKES:
                path = root / "strokes" / (ch + ".json")
                STROKES[ch] = json.loads(path.read_text())["medians"]


THEMES = [
    "tea",
    "party",
    "tea",
    "hotel",
    "train",
    "market",
    "market",
    "market",
    "city",
    "city",
    "tea",
    "tea",
    "tea",
    "market",
    "home",
    "school",
    "city",
    "city",
    "home",
    "city",
    "city",
    "train",
    "rain",
    "park",
    "tea",
    "school",
    "party",
    "city",
    "hotel",
    "tea",
]


# The drawn places and the lesson words that belong to them.
PLACES = {
    "tea": "tea coffee drink water milk juice sugar cup cafe restaurant eat food rice noodles meal dish dinner lunch breakfast hungry thirsty menu tasty",
    "market": "buy buying shop shopping store market price money yuan pay cheap expensive fruit apple vegetable clothes sell",
    "home": "home house family mom dad mother father brother sister son daughter child kid sleep bed room dog cat cook clean live",
    "school": "school student teacher class study learn book read write character language chinese homework exam word",
    "hotel": "hotel reservation reception luggage",
    "train": "train station ticket travel trip bus subway airport plane car taxi ride",
    "rain": "rain raining umbrella weather snow cloudy",
    "party": "party birthday celebrate celebration gift holiday festival dance",
    "city": "city street direction directions road office hospital doctor bank where turn map",
    "park": "greet greeting hello meet meeting name introduce introducing friend goodbye walk sport run play tree",
}
PLACE = {word: place for place, words in PLACES.items() for word in words.split()}
GREET = re.compile(r"\b(?:greet|hello|meet|introduc)")


def theme_for(u):
    """Choose the drawn place by what the lesson is about, the title counts most."""
    votes = dict.fromkeys(PLACES, 0)
    for text, weight in [(u.scene, 4)] + [(p.gloss, 1) for p in u.words]:
        for word in re.findall("[a-z]+", text.lower()):
            place = PLACE.get(word) or PLACE.get(word.removesuffix("s"))
            if place:
                votes[place] += weight
    best = max(votes, key=votes.get)
    return best if votes[best] else "park"


def theme_of(n):
    return CURRENT_THEME or THEMES[slot(n)]


@lru_cache(60)
def font(size, bold=True):
    return ImageFont.truetype(
        "NotoSansCJK-" + ("Bold" if bold else "Regular") + ".ttc", size, index=2
    )


@lru_cache(4096)
def width(s, size, bold=True):
    return font(size, bold).getlength(s)


def label(d, xy, s, size, color=INK, anchor="mm", limit=1150, bold=True):
    while size > 18 and width(s, size, bold) > limit:
        size -= 2
    f = font(size, bold)
    x, y = xy
    box = d.textbbox((x, y), s, font=f, anchor=anchor)
    if (
        box[0] < 0
        or box[1] < 0
        or box[2] > 1280
        or box[3] > 720
        or box[2] - box[0] > limit + 5
    ):
        raise ValueError("unsafe text bounds")
    d.text(xy, s, font=f, anchor=anchor, fill=color)


def dot(d, x, y, r, c):
    d.ellipse((x - r, y - r, x + r, y + r), fill=c)


def pill(d, x, y, w, h, c):
    d.rounded_rectangle((x, y, x + w, y + h), h // 2, c)


def star(d, x, y, r, c):
    d.polygon(
        [
            (
                x + math.cos(i * math.pi / 4) * r * (0.33 if i % 2 else 1),
                y + math.sin(i * math.pi / 4) * r * (0.33 if i % 2 else 1),
            )
            for i in range(8)
        ],
        c,
    )


def logo(d, x, y):
    pill(d, x, y, 58, 47, CORAL)
    d.polygon([(x + 11, y + 38), (x + 9, y + 54), (x + 31, y + 40)], CORAL)
    d.line(
        [
            (x + 13, y + 32),
            (x + 19, y + 15),
            (x + 29, y + 27),
            (x + 39, y + 15),
            (x + 45, y + 32),
        ],
        WHITE,
        5,
        joint="curve",
    )
    dot(d, x + 29, y + 9, 3, GOLD)


@lru_cache(56)
def actor(mia, mouth, blink, wave, happy, size):
    # Draw at double resolution for smooth edges. Each pose has a transparent silhouette.
    im = Image.new("RGBA", (640, 800))
    d = ImageDraw.Draw(im)
    fur = "#FFF0D7" if mia else "#FF873E"
    jacket = "#7754C6" if mia else TEAL
    shadow = "#F5C596" if mia else "#DA532E"
    for side in (-1, 1):
        x = 320 + side * 123
        if mia:
            d.ellipse((x - 69, 12, x + 69, 331), fur, INK, 9)
            d.ellipse((x - 39, 56, x + 39, 282), "#FFA79D")
        else:
            tip = x + side * 93
            pts = [(x - 103, 326), (tip, 65), (x + 103, 326)]
            d.polygon(pts, fur)
            d.line(pts, INK, 10, joint="curve")
            d.polygon([(x - 65, 307), (tip - side * 14, 129), (x + 66, 298)], shadow)
    d.rounded_rectangle((126, 510, 514, 910), 178, jacket, INK, 9)
    d.polygon([(230, 561), (320, 688), (410, 561)], WHITE)
    d.line([(267, 656), (267, 722)], WHITE, 7)
    d.line([(373, 656), (373, 722)], WHITE, 7)
    for side in (-1, 1):
        raised = wave and (side == (-1 if mia else 1))
        x = 320 + side * 229
        end = 492 if raised else 778
        for c, r in [(INK, 108), (jacket, 90)]:
            d.line([(320 + side * 141, 638), (x, end)], c, r)
        if raised:
            dot(d, x, end, 60, INK)
            dot(d, x, end, 51, fur)
            for k in (-1, 0, 1):
                dot(d, x + k * 23, end - 23, 9, shadow)
            dot(d, x, end + 9, 19, shadow)
    d.rounded_rectangle((70, 180, 570, 598), 202, fur, INK, 9)
    if not mia:
        for x in (216, 424):
            d.ellipse((x - 123, 396, x + 123, 555), PAPER)
        d.ellipse((199, 421, 441, 587), PAPER)
    else:
        for x in (392, 478):
            d.ellipse((x - 49, 166, x + 49, 231), CORAL, INK, 6)
        dot(d, 435, 202, 25, GOLD)
    for x in (209, 431):
        d.ellipse(
            (x - 65 if x < 320 else x + 5, 445, x - 5 if x < 320 else x + 65, 474),
            "#FF9F88",
        )
        d.arc((x - 24, 320, x + 24, 353), 196, 344, INK, 8)
        if blink or happy:
            d.arc((x - 29, 384, x + 29, 448), 190, 350, INK, 11)
        else:
            d.ellipse((x - 24, 364, x + 24, 438), INK)
            dot(d, x + 6, 383, 8, WHITE)
        if not mia:
            d.ellipse((x - 82, 327, x + 82, 481), outline=INK, width=10)
    if not mia:
        d.arc((286, 377, 354, 433), 195, 345, INK, 10)
    d.rounded_rectangle((299, 431, 341, 454), 11, "#D86060" if mia else INK)
    if mouth:
        h = 15 + mouth * 13
        d.ellipse((288, 473, 352, 473 + h), INK)
        d.ellipse((303, 464 + h, 337, 470 + h), "#FF9285")
    else:
        d.arc((280, 453, 360, 509), 12, 168, INK, 9)
    return im.resize((size, round(size * 1.25)), Image.Resampling.LANCZOS)


def place(im, mia, x, bottom, size, mouth=0, blink=False, wave=False, happy=False):
    a = actor(mia, mouth, blink, wave, happy, size)
    im.paste(a, (round(x - size / 2), round(bottom - a.height)), a)


@lru_cache(6)
def scene(theme):
    im = Image.new("RGB", (460, 540), "#B4E6F3" if theme != "rain" else "#97AFCC")
    d = ImageDraw.Draw(im)
    dot(d, 328, 102, 64, "#FFE494")
    for x, y in [(56, 76), (270, 143), (398, 62)]:
        pill(d, x - 49, y, 110, 24, WHITE)
        dot(d, x, y, 23, WHITE)
        dot(d, x - 23, y, 16, WHITE)
    for x, h in enumerate([150, 190, 126, 180, 210, 177, 142]):
        d.rectangle((x * 74, 440 - h, x * 74 + 69, 469), "#81BDCE")
        for y in range(456 - h, 413, 37):
            pill(d, x * 74 + 12, y, 36, 13, "#B9E6EE")
    for x in [0, 431]:
        d.rectangle((x - 10, 250, x + 10, 490), "#98715A")
        for dx, y, r in [(0, 239, 58), (-39, 286, 52), (27, 312, 68)]:
            dot(d, x + dx, y, r, "#60B994")
    d.rectangle((0, 424, 460, 540), "#89CDB1")
    if theme in {"tea", "market", "party"}:
        for x in range(0, 470, 58):
            c = CORAL if x % 116 == 0 else WHITE
            d.rectangle((x, 0, x + 58, 53), c)
            dot(d, x + 29, 52, 29, c)
        for x in (48, 397):
            d.line((x, 73, x, 145), INK, 4)
            d.rounded_rectangle((x - 27, 124, x + 27, 196), 26, "#EB523F")
            for y in (126, 187):
                pill(d, x - 18, y, 36, 7, GOLD)
            d.line((x, 196, x, 215), CORAL, 6)
        if theme == "party":
            for j in range(7):
                x = j * 72
                d.polygon(
                    [(x, 86), (x + 54, 86), (x + 22, 132)], (BLUE, GOLD, MINT)[j % 3]
                )
    elif theme == "train":
        d.rounded_rectangle((10, 134, 455, 360), 53, WHITE, INK, 4)
        d.rectangle((11, 282, 455, 296), CORAL)
        for j in range(4):
            d.rounded_rectangle((34 + 105 * j, 166, 108 + 105 * j, 253), 16, INK)
        d.line((0, 361, 460, 361), INK, 13)
    elif theme in {"home", "school", "hotel"}:
        c = {"home": "#F9BA78", "school": "#F1A18D", "hotel": "#D7BAEC"}[theme]
        d.rectangle((37, 169, 427, 476), c)
        d.polygon([(5, 178), (231, 60), (455, 178)], BLUE)
        for x in (72, 189, 310):
            d.rounded_rectangle((x, 209, x + 80, 287), 9, WHITE)
            d.line((x + 40, 209, x + 40, 285), c, 5)
        dot(d, 231, 124, 27, WHITE)
        d.line([(231, 108), (231, 124), (244, 131)], INK, 4)
    elif theme == "rain":
        for j in range(26):
            x = (j * 107) % 460
            y = (j * 53) % 312
            d.line((x, y, x - 9, y + 21), WHITE, 4)
    else:
        d.polygon([(142, 304), (223, 61), (307, 304)], TEAL)
        for y in (130, 188, 253):
            d.polygon([(223 - y // 2, y), (223, y - 35), (223 + y // 2, y)], CORAL)
    return im


def backdrop(im, n):
    card = scene(theme_of(n))
    im.paste(card, (768, 103), mask=mask())


@lru_cache(1)
def mask():
    m = Image.new("L", (460, 540))
    ImageDraw.Draw(m).rounded_rectangle((0, 0, 459, 539), 40, 255)
    return m


def prop(d, n):
    d.rounded_rectangle((768, 586, 1227, 644), 26, "#D08657")
    pill(d, 768, 582, 459, 19, "#FFCF8F")
    theme = theme_of(n)
    if theme == "tea":
        d.ellipse((1090, 522, 1141, 569), outline=WHITE, width=11)
        d.rounded_rectangle((1023, 510, 1110, 586), 18, WHITE)
        d.ellipse((1027, 505, 1107, 526), "#B67038", WHITE, 4)
        for x in [1046, 1073]:
            d.arc((x, 466, x + 19, 503), 90, 238, WHITE, 4)
    elif theme == "market":
        for x, c in [(889, CORAL), (948, GOLD), (912, "#FF9237")]:
            dot(d, x, 553, 32, c)
            d.ellipse((x, 509, x + 24, 529), TEAL)
    else:
        for j, c in enumerate((INK, GOLD, CORAL)):
            pill(d, 809 + 8 * (j % 2), 568 - j * 18, 111, 18, c)
            pill(d, 822 + 8 * (j % 2), 573 - j * 18, 91, 7, WHITE)
    if GREETING if CURRENT_THEME else slot(n) == 1:
        d.rounded_rectangle((952, 513, 1068, 570), 10, WHITE, INK, 3)
        label(d, (1010, 541), "HELLO", 25, BLUE)


def steps_row(d, number, name, steps, now):
    """Where the learner is: the part of the lesson and its steps, the current one stands out."""
    w = round(width(name.upper(), 22)) + 32
    pill(d, 72, 129, w, 43, INK)
    label(d, (72 + w / 2, 149), name.upper(), 22, WHITE)
    x, room = 72 + w + 18, 652 - (72 + w + 18)
    size = next(s for s in range(23, 13, -1) if sum(width(t, s) for t in steps) + 22 * (len(steps) - 1) <= room)
    for k, step in enumerate(steps):
        label(d, (x, 149), step, size, TEAL if k == now else "#5E6B7A" if k < now else "#8A949E", "lm")
        if k == now:
            d.rounded_rectangle((x, 168, x + width(step, size), 172), 2, TEAL)
        x += width(step, size) + 22


def plan_card(d, text):
    """All goals of the lesson stay on the screen, the one that is read stands out."""
    label(d, (394, 222), "In this lesson you will", 34, INK, limit=600)
    gap = 118 if len(PLAN) < 3 else 98
    for k, goal in enumerate(PLAN):
        now = text.split(", ", 1)[1].lower() == goal.lower() + "."
        y = 318 + k * gap
        d.rounded_rectangle((80, y - gap * 0.42, 708, y + gap * 0.42), 20, "#FFF1C8" if now else "#F4F1EA")
        dot(d, 122, y, 24, CORAL if now else TEAL)
        label(d, (122, y), str(k + 1), 27, WHITE)
        wide = lambda t: width(t, 27) <= 535  # noqa: E731
        words = goal.split()
        cut = len(words) if wide(goal) else next(j for j in range(len(words) - 1, 0, -1) if wide(" ".join(words[:j])))
        rows = [r for r in (" ".join(words[:cut]), " ".join(words[cut:])) if r]
        for j, row in enumerate(rows):
            label(d, (162, y + (j - (len(rows) - 1) / 2) * 34), row, 27, INK, "lm", 535)


def recap_card(d, phrase):
    """The phrases of the lesson together, for a photo of the screen."""
    for k, p in enumerate(KEYS):
        y = 236 + k * 105
        if p == phrase:
            d.rounded_rectangle((68, y - 49, 720, y + 51), 18, "#FFF1C8")
        label(d, (90, y - 22), shown(p), 38, INK, "lm", 610)
        label(d, (90, y + 12), p.pinyin, 23, TEAL, "lm", 610)
        label(d, (90, y + 37), p.gloss, 23, "#5E6B7A", "lm", 610)


@lru_cache(12)
def base(n, i):
    part = LAYOUT.place(i) if LAYOUT else None
    # In a written lesson the background changes with the part, not with every chapter.
    dark = part[0] == 2 if part else i in (4, 6, 9, 11)
    im = Image.new("RGB", (1280, 720), INK if dark else PAPER)
    d = ImageDraw.Draw(im)
    logo(d, 51, 27)
    fg = WHITE if dark else INK
    label(d, (124, 49), "Mandarin Minutes", 30, fg, "lm")
    label(
        d,
        (1226, 49),
        f"LESSON  {n:02}    /    {(CURRENT_TITLE or lesson_at(n).topic)}",
        26,
        fg,
        "rm",
        730,
    )
    backdrop(im, n)
    d.rounded_rectangle((49, 109, 739, 650), 40, "#10203C" if dark else "#EADCC3")
    d.rounded_rectangle((49, 103, 739, 643), 40, WHITE)
    if part:
        steps_row(d, *part)
    else:
        pill(d, 78, 129, 64, 43, INK)
        label(d, (110, 149), f"{i + 1:02}", 23, WHITE)
        label(d, (160, 149), TITLES[i].upper(), 23, TEAL, "lm")
    for j in range(12):
        pill(
            d,
            52 + j * 99,
            677,
            87,
            10,
            MINT if j < i else "#385075" if dark else "#DDD6C9",
        )
    return im


def poster(n, phase=1, end=False):
    lesson = lesson_at(n)
    im = Image.new("RGB", (1280, 720), INK)
    d = ImageDraw.Draw(im)
    for x, y, r, c in [
        (1100, 353, 435, "#243D72"),
        (1030, 390, 355, TEAL),
        (1048, 421, 292, MINT),
    ]:
        dot(d, x, y, r, c)
    for x, y, r, c in [
        (635, 80, 20, GOLD),
        (734, 161, 13, MINT),
        (1188, 106, 26, WHITE),
        (612, 497, 14, MINT),
        (670, 544, 28, CORAL),
    ]:
        star(d, x, y, r, c)
    logo(d, 66, 54)
    label(d, (142, 76), "Mandarin Minutes", 31, WHITE, "lm")
    pill(d, 68, 170, 234, 61, CORAL)
    label(d, (185, 198), "RECAP" if end else f"LESSON  {n:02}", 33, WHITE)
    title = "See you soon!" if end else (CURRENT_TITLE or lesson.topic)
    if len(title) > 13 and " " in title:
        parts = title.rsplit(" ", 1)
    else:
        parts = [title]
    for j, s in enumerate(parts):
        label(d, (64, 353 + (j - (len(parts) - 1) / 2) * 94), s, 87, WHITE, "lm", 595)
    label(
        d,
        (70, 490),
        "   ·   ".join(list(SYL)[:2]) if SYL else (CURRENT_TITLE or lesson.topic),
        60,
        GOLD,
        "lm",
        555,
    )
    pill(d, 68, 585, 462, 64, MINT)
    label(
        d,
        (299, 615),
        "Subscribe for the next lesson" if end else "LISTEN  •  REPEAT  •  SPEAK",
        27,
    )
    if end:
        d.rounded_rectangle((765, 170, 1210, 422), 26, INK, WHITE, 4)
        label(d, (988, 296), "Keep learning", 34, WHITE)
        place(im, False, 922, 746, 225, wave=True, happy=True)
        place(im, True, 1106, 746, 208, happy=True)
    else:
        place(im, False, 883, 758 + int((1 - phase) * 150), 410, wave=True)
        place(im, True, 1110, 774 + int((1 - phase) * 205), 363, happy=True)
    return im


@lru_cache(1024)
def wrap(s, maximum=600):
    for size in range(58, 25, -2):
        lines = [[]]
        for j, w in enumerate(s.split()):
            if width(w, size) > maximum:
                break
            if width(" ".join([v for _, v in lines[-1]] + [w]), size) > maximum:
                lines.append([])
            lines[-1].append((j, w))
        else:
            if len(lines) * size * 1.35 < 305:
                return size, lines
    raise ValueError("unreadable cue")


def karaoke(d, s, active, dy=0):
    # The Chinese font draws the curly quotation marks as wide as a character.
    s = s.replace("“", '"').replace("”", '"')
    size, rows = wrap(s)
    for k, row in enumerate(rows):
        step = width(" ", size)
        x = (
            394
            - (sum(width(word, size) for _, word in row) + (len(row) - 1) * step) / 2
        )
        y = 376 + (k - (len(rows) - 1) / 2) * size * 1.35 + dy
        for index, word in row:
            w = width(word, size)
            if index == active:
                d.rounded_rectangle(
                    (x - 4, y - size * 0.59, x + w + 4, y + size * 0.7), 9, GOLD
                )
            label(d, (x, y), word, size, INK, "lm")
            x += w + step


CURVES = [
    [(0, 14), (1, 14)],
    [(0, 0), (1, 0)],
    [(0, 24), (0.4, 18), (1, 0)],
    [(0, 14), (0.48, 27), (1, 4)],
    [(0, 0), (1, 27)],
]


def trace_path(d, pts, amount, color, thick):
    distances = [math.dist(a, b) for a, b in itertools.pairwise(pts)]
    remaining = amount * sum(distances)
    done = [pts[0]]
    for a, b, dist in zip(pts, pts[1:], distances):
        if dist > remaining:
            done.append(tuple(i + (j - i) * remaining / dist for i, j in zip(a, b)))
            break
        done.append(b)
        remaining -= dist
    if len(done) > 1:
        d.line(done, color, thick, joint="curve")
    dot(d, *done[-1], thick / 2, color)
    return done[-1]


def brush(d, ch, x, y, size, progress, color):
    paths = STROKES[ch]
    p = progress * len(paths)
    nib = None
    for j, path in enumerate(paths):
        pts = [
            (x + (a - 512) * size / 1024, y + (392 - b) * size / 1024) for a, b in path
        ]
        trace_path(d, pts, 1, "#DAE0DF", max(4, size // 16))
        if p > j:
            nib = trace_path(d, pts, min(1, p - j), color, max(5, size // 15))
    if nib and progress < 1:
        u, v = nib
        dot(d, u, v, 8, INK)
        d.line((u + 2, v - 2, u + 25, v - 32), INK, 7)
        dot(d, u + 26, v - 33, 5, GOLD)


def two_rows(d, p, syllables, marks, active, tones, note=None):
    """A long sentence breaks at its pause, or in the middle. Colors alone show the tones."""
    count = len(syllables)
    pauses = [j + 1 for j, m in enumerate(marks[:-1]) if m and j < 8 and count - j <= 9]
    cut = min(pauses, key=lambda j: abs(j - count / 2)) if pauses else (count + 1) // 2
    spacing = 617 // max(cut, count - cut)
    size = min(80, spacing - 14)
    for j, (ch, syl) in enumerate(zip(p.hanzi, syllables, strict=True)):
        row = j >= cut
        length, place = (count - cut, j - cut) if row else (cut, j)
        x, y = 394 + (place - (length - 1) / 2) * spacing, 252 + 150 * row
        color = TONES[tones[j]]
        if active == j:
            d.rounded_rectangle((x - spacing * 0.47, y - 52, x + spacing * 0.47, y + 86), 16, "#FFF1C8")
        label(d, (x, y), ch, size, color)
        if marks[j]:
            low = 0.2 if marks[j] in "，。" else 0.05
            label(d, (x + size * 0.47, y + size * low), marks[j], 40, INK, "lm")
        label(d, (x, y + 62), syl, 30, color, limit=spacing - 4)
    if note:
        return note_rows(d, note)
    if width(p.gloss, 28) > 592:
        # A long translation takes two rows, one row would be too small for a phone.
        words = p.gloss.split()
        half = min(range(1, len(words)), key=lambda j: abs(width(" ".join(words[:j]), 30) - width(" ".join(words[j:]), 30)))
        label(d, (394, 562), " ".join(words[:half]), 34, INK, limit=592)
        label(d, (394, 602), " ".join(words[half:]), 34, INK, limit=592)
    else:
        label(d, (394, 579), p.gloss, 40, INK, limit=592)


def heard(p, syllables):
    """The tones that the voice says, clause by clause like yunxi.tokens: 你 rises in 你好. 0 is a light syllable."""
    tones, at = [], 0
    for part, _ in clauses(shown(p)):
        tones += pronounced(" ".join(syllables[at : at + len(part)]), part)
        at += len(part)
    return [t % 5 for t in tones] if len(tones) == len(syllables) else [tone(s) for s in syllables]


def note_rows(d, text):
    """What the voice explains about the word above it."""
    # The Chinese font draws the curly quotation marks as wide as a character.
    text = text.replace("“", '"').replace("”", '"')
    words = text.split()
    cut = len(words)
    if width(text, 34) > 592:
        cut = min(range(1, cut), key=lambda j: abs(width(" ".join(words[:j]), 30) - width(" ".join(words[j:]), 30)))
    rows = [r for r in (" ".join(words[:cut]), " ".join(words[cut:])) if r]
    for j, row in enumerate(rows):
        label(d, (394, 582 + (j - (len(rows) - 1) / 2) * 42), row, 34, INK, limit=592)


def vocab(d, p, active, stroke, anim, note=None):
    # What is heard: 假 is jiǎ as a word of the lesson and jià as a part of 放假. The list serves the oldest phrases, written in one word.
    syllables = p.pinyin.split()
    if len(syllables) != len(p.hanzi):
        syllables = SYL[p.hanzi]
    tones = heard(p, syllables)
    count = len(syllables)
    marks = beside(p)
    if count > 9:
        return two_rows(d, p, syllables, marks, active, tones, note if LAYOUT else None)
    spacing = min(207, 617 // count)
    for j, (ch, syl) in enumerate(zip(p.hanzi, syllables, strict=True)):
        x = 394 + (j - (count - 1) / 2) * spacing
        t, written = tones[j], tone(syl)
        color = TONES[t]
        if active == j:
            d.rounded_rectangle(
                (x - spacing * 0.46, 205, x + spacing * 0.46, 494), 25, "#FFF1C8"
            )
        if stroke is None:
            size = min(134, spacing - 14)
            label(d, (x, 298), ch, size, color)
            if marks[j]:
                low = 0.2 if marks[j] in "，。" else 0.05
                label(d, (x + size * 0.47, 298 + size * low), marks[j], max(34, round(size * 0.55)), INK, "lm")
        else:
            side = min(151, spacing - 20)
            d.rectangle(
                (x - side / 2, 305 - side / 2, x + side / 2, 305 + side / 2),
                outline="#E0DCD4",
                width=2,
            )
            brush(d, ch, x, 305, side, max(0, min(1, stroke * count - j)), color)
        label(d, (x, 415), syl, 43, color, limit=spacing - 6)
        pts = [(x + min(74, spacing - 12) * (u - 0.5), 452 + v) for u, v in CURVES[t]]
        d.line(pts, "#D6DEDF", 5)
        trace_path(d, pts, anim if j == active else 1, color, 5)
        name = f"{written} → {t}" if t and written and t != written else str(t)
        label(
            d,
            (x, 517),
            ("TONE " + name if width("TONE " + name, 18) <= spacing - 8 else name) if t else "LIGHT",
            18,
            color,
            limit=spacing - 8,
        )
    # A piece of a long line shows the translation of the whole line, in two rows when one would be too small to read.
    if not note and (p.gloss.startswith("from ") or (LAYOUT and len(p.gloss) > 45)) and width(p.gloss, 28) > 592:
        note = p.gloss
    if note:
        return note_rows(d, note)
    label(d, (394, 579), p.gloss, 40, INK, limit=592)


def frame(
    n,
    i,
    line,
    progress,
    practice,
    remain,
    ratio,
    active,
    mouth,
    blink,
    stroke,
    anim,
    cloud,
):
    im = base(n, i).copy()
    d = ImageDraw.Draw(im)
    if progress > 0.01:
        pill(
            d,
            52 + i * 99,
            677,
            max(10, int(progress * 87)),
            10,
            TEAL if i not in (4, 6, 9, 11) else MINT,
        )
    mia = line.speaker == "luna" and cloud
    joy = line.style == "praise" or i == 10
    if i in LAYOUT.both if LAYOUT else i == 7:
        place(
            im,
            False,
            902,
            609,
            255,
            0 if mia else mouth,
            blink,
            not mia and not practice,
            mia,
        )
        place(
            im,
            True,
            1106,
            606,
            238,
            mouth if mia else 0,
            blink,
            mia and not practice,
            not mia,
        )
    else:
        place(
            im,
            mia,
            998,
            608,
            336,
            mouth,
            blink,
            practice or line.style in ("welcome", "question", "praise"),
            joy and not mouth,
        )
    prop(d, n)
    pill(d, 886, 123, 224, 51, INK)
    label(
        d,
        (998, 146),
        "YOUR TURN"
        if practice
        else "LISTEN"
        if line.hidden or line.echo==1
        else "LISTEN AGAIN"
        if line.echo==2
        else "MANDARIN"
        if line.phrase
        else "MIA"
        if mia
        else "ALEX",
        24,
        WHITE,
    )
    if practice and line.phrase and not line.hidden:
        # The learner repeats what is in front of the eyes. The time left is a small ring in the corner.
        vocab(d, line.phrase, active, stroke, anim, line.hint or None)
        d.ellipse((671, 122, 721, 172), outline="#DAE0DF", width=6)
        d.arc((671, 122, 721, 172), -90, -90 + 360 * ratio, TEAL, 6)
        label(d, (696, 146), str(max(1, math.ceil(remain))), 24, INK)
    elif practice:
        # Countdown lives on the lesson card, away from the character.
        d.ellipse((300, 216, 488, 404), fill=INK)
        d.arc((309, 225, 479, 395), -90, -90 + 360 * ratio, MINT, 12)
        label(d, (394, 304), str(max(1, math.ceil(remain))), 72, WHITE)
        story = LAYOUT is order.STORY
        label(d, (394, 458), "What did you hear?" if line.hidden else "Say it in Chinese" if LAYOUT and line.style == "question" else "Your turn!", 45)
        hint = ("Answer in Chinese" if story else "Say it in English") if line.hidden else "Speak out loud"
        if line.style == "question" and not line.hidden:
            hint = line.text.replace("“", '"').replace("”", '"')
        if width(hint, 25) > 590:
            words = hint.split()
            cut = min(
                range(1, len(words)),
                key=lambda j: max(
                    width(" ".join(words[:j]), 25), width(" ".join(words[j:]), 25)
                ),
                default=1,
            )
            label(d, (394, 519), " ".join(words[:cut]), 26, TEAL, limit=585)
            label(d, (394, 557), " ".join(words[cut:]), 26, TEAL, limit=585)
        else:
            label(d, (394, 531), hint, 31, TEAL, limit=585)
    elif line.hidden:
        for j in range(21):
            x = 194 + 20 * j
            h = 10 + abs(math.sin(j * 0.73 + mouth)) * (68 - abs(10 - j) * 4)
            pill(d, x, 320 - h, 12, 2 * h, TEAL if j % 3 else CORAL)
        label(d, (394, 465), "Listen closely", 52)
        label(d, (394, 541), "Answer the question." if LAYOUT is order.STORY else "Meaning first. No hints.", 29, TEAL)
    elif line.card:
        vocab(d, line.card, -1, None, 1, line.hint or line.text)
    elif line.style == "plan" and PLAN:
        plan_card(d, line.text)
    elif line.style == "recap" and KEYS:
        recap_card(d, line.phrase)
    elif line.phrase:
        vocab(d, line.phrase, active, stroke, anim)
    else:
        karaoke(d, line.text, active)
        label(
            d,
            (394, 581),
            ("Say it in Chinese" if LAYOUT else "Answer in Mandarin")
            if line.style == "question"
            else "Listen and repeat"
            if line.gap >= 4
            else "Mandarin Minutes"
            if i == 0
            else (CURRENT_TITLE or lesson_at(n).topic),
            26,
            TEAL,
            limit=594,
        )
    return im
