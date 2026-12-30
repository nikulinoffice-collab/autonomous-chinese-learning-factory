"""Make the pictures of the advert, src/acl_factory/ad/*.png, from cuttings of the owner's book.

The book itself is sold and stays out of the repository. The folder needs: HSK 1 cover.png, week.png, lesson.png, words.png and
exam.png (pieces of pages), wb1.png and wb3.png (workbook), front.png and back.png (word cards).
python tools/build_ad.py FOLDER     (needs PYTHONPATH=src and the Noto CJK fonts)
"""

import math
import sys
from pathlib import Path

from PIL import Image, ImageDraw

from acl_factory import art

SRC = Path(sys.argv[1])
OUT = Path(art.__file__).with_name("ad")
COVER = Image.open(SRC / "HSK 1 cover.png").convert("RGB")
PIC = {n: Image.open(SRC / f"{n}.png").convert("RGB") for n in "week lesson words exam wb1 wb3 front back".split()}
PAGES = [("week", "15 weeks of lessons"), ("lesson", "105 lessons with dialogues"), ("words", "300 HSK 1 words"), ("exam", "5 practice exams")]
PARTS = [("Book", "308 pages, PDF"), ("Audio", "150 tracks"), ("Word cards", "300 cards, PDF"), ("Workbook", "82 pages, PDF"), ("Anki cards", "300 words")]


def book(h=418):
    w = round(h * COVER.width / COVER.height)
    im = Image.new("RGBA", (w + 26, h + 26))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((12, 14, w + 22, h + 22), 12, "#E4DCCB")
    d.rounded_rectangle((6, 6, w + 12, h + 10), 8, "#FFFFFF", art.INK, 2)
    for j in (3, 6):
        d.line((w + j, 8, w + j, h + 6), "#C9CED6", 1)
    m = Image.new("L", (w, h))
    ImageDraw.Draw(m).rounded_rectangle((0, 0, w - 1, h - 1), 8, 255)
    im.paste(COVER.resize((w, h), Image.Resampling.LANCZOS), (0, 0), m)
    return im


def fit(im, w, h):
    k = min(w / im.width, h / im.height)
    return im.resize((round(im.width * k), round(im.height * k)), Image.Resampling.LANCZOS)


def framed(im, w, h):
    p = fit(im, w - 4, h - 4)
    out = Image.new("RGB", (p.width + 4, p.height + 4), "#C5CCD6")
    out.paste(p, (2, 2))
    return out


def page(name, text):
    im = Image.new("RGB", (386, 240), "#F4F1EA")
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((7, 7, 378, 195), 10, "#FFFFFF")
    p = fit(PIC[name], 364, 180)
    im.paste(p, (193 - p.width // 2, 101 - p.height // 2))
    art.label(d, (193, 216), text, 25, art.INK, limit=370)
    return im


def part(j, lit):
    im = Image.new("RGB", (216, 284), art.GOLD if lit else "#F4F1EA")
    d = ImageDraw.Draw(im)
    if j == 0:
        p = framed(COVER, 140, 194)
        im.paste(p, (108 - p.width // 2, 12))
    elif j == 1:
        d.ellipse((42, 18, 174, 150), art.TEAL)
        d.polygon([(66, 70), (84, 70), (108, 48), (108, 120), (84, 98), (66, 98)], art.WHITE)
        for q in (18, 34):
            d.arc((112 - q, 84 - q, 112 + q, 84 + q), -50, 50, art.WHITE, 7)
        for k in range(17):
            h = 5 + abs(math.sin(k * 0.9)) * 13
            art.pill(d, 22 + k * 10.3, 182 - h, 6, 2 * h, art.CORAL if k % 3 == 0 else art.TEAL)
    elif j == 2:
        for n, x, y in (("front", 12, 12), ("back", 56, 106)):
            im.paste(framed(PIC[n], 146, 100), (x, y))
    elif j == 3:
        im.paste(framed(PIC["wb1"], 120, 168), (16, 14))
        im.paste(framed(PIC["wb3"], 124, 176), (80, 30))
    else:
        d.rounded_rectangle((52, 10, 164, 206), 18, art.INK)
        d.rounded_rectangle((59, 22, 157, 194), 10, "#FFFEF9")
        art.label(d, (108, 62), "好", 54)
        d.line((68, 98, 148, 98), "#C5CCD6", 2)
        art.label(d, (108, 118), "hǎo", 24, "#0F7A5A")
        art.label(d, (108, 145), "good", 21)
        art.dot(d, 108, 174, 11, art.BLUE)
        d.polygon([(105, 168), (105, 180), (114, 174)], art.WHITE)
    name, sub = PARTS[j]
    art.label(d, (108, 230), name, 28, limit=204)
    art.label(d, (108, 260), sub, 20, art.INK if lit else "#46566B", limit=204)
    return im


OUT.mkdir(exist_ok=True)
book().save(OUT / "book.png", optimize=True)
for j, row in enumerate(PAGES):
    page(*row).save(OUT / f"page{j}.png", optimize=True)
for j in range(len(PARTS)):
    part(j, False).save(OUT / f"part{j}.png", optimize=True)
    if j:  # the book is named a line before, so its tile never lights up
        part(j, True).save(OUT / f"part{j}-lit.png", optimize=True)
