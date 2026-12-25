"""Method 2, December 25: tones for beginners, old words inside new sentences, and one long story in HSK 5 and 6.

Only a lesson whose plan says so is built this way. Released lessons are restored by their old script.
"""

from .curriculum import Phrase

FROM = 5  # the first HSK level that is told as a story
LINE, ENGLISH = 18, 14  # Hanzi and English words of one sentence of the story
# The Chinese voice leads these chapters. Every word is known long before HSK 5.
CUES = {
    "listen": ("请听故事", "Please listen to the story."),
    "again": ("请再听一次", "Please listen once more."),
    "answer": ("请回答问题", "Please answer the questions."),
    "tell": ("现在你来说", "Now you say it."),
}
HEARD = {1: "starts high and stays level", 2: "rises", 3: "starts low", 4: "starts high and falls"}


def told(plan):
    return bool(plan and plan.get("tale"))


def phrases(rows, marks=None):
    """Sentences outside the ten of the lesson: with their reading and the pauses of the author."""
    from .agents import english, join_clauses, normalize_hanzi, reading
    from .punctuation import marked, voiced

    out = []
    for z, g in rows:
        z, g = normalize_hanzi(join_clauses(z), 1, LINE), english(g, ENGLISH)
        pauses = (marks or {}).get(z, "")
        out.append(Phrase(z, voiced(marked(z, g, pauses), reading(z)), g, pauses))
    return tuple(out)


def cue(key):
    return phrases([CUES[key]])[0]


def recalled(rows, mem, taken=()):
    """The old words that the new sentences bring back, the longest unseen first. At most seven, as before."""
    from .course_engine import select_due
    from .course_map import words

    said = {w for z, _ in rows for w in words(z)}
    pool = {z: r for z, r in mem.items() if z in said and z not in taken and not r.get("form")}
    return select_due(max((r["first"] for r in mem.values()), default=0) + 1, pool, 7) if pool else ()


def tone_drill(u, say, ask):
    """Recall a word and mend its tone, then hear two words and tell which one has the tone."""
    from .lesson_v2 import Line, tone
    from .tones import pronounced

    first = lambda p: pronounced(p.pinyin, p.hanzi)[0]  # noqa: E731
    three = u.review[:3]
    pair = next(
        ((a, b) for i, a in enumerate(three) for b in three[i + 1 :] if first(a) != first(b) and {first(a), first(b)} <= HEARD.keys()), None
    )
    if len(three) < 3:
        return None
    if not pair:
        # Three words of one tone: the one with the clearest tone is mended, the others are recalled.
        a, b, c = sorted(three, key=lambda p: first(p) not in HEARD)
        return [*ask("Translate. " + a.gloss, a), Line(tone(a), "coach"), say(a, 4.5), *ask("Translate. " + b.gloss, b), *ask("Translate. " + c.gloss, c)]
    rest = next(p for p in three if p not in pair)
    # The right answer changes its place from lesson to lesson.
    asked = pair[len(u.scene) % 2]
    return [
        *ask("Translate. " + rest.gloss, rest), Line(tone(rest), "coach"), say(rest, 4.5), say(pair[0]), say(pair[1]),
        Line(f"Which word {HEARD[first(asked)]}, the first or the second?", "question", 4.5, speaker="luna"),
        Line("The first one." if asked is pair[0] else "The second one.", "answer", speaker="luna"), say(asked),
    ]
