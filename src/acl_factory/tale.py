"""Method 2, December 25: tones for beginners, old words inside new sentences, and one long story in HSK 5 and 6.

Only a lesson whose plan says so is built this way. Released lessons are restored by their old script.
"""

from dataclasses import replace

from .curriculum import Phrase

FROM = 5  # the first HSK level that is told as a story
KEPT = 4  # sentences with old words that stay in their own chapter
LINE, ENGLISH = 18, 14  # Hanzi and English words of one sentence of the story
TITLES = (
    "Welcome", "The story begins", "The story goes on", "Key vocabulary", "Part one again", "Grammar in action",
    "Questions", "Part two again", "Tell the story", "Old words, new sentences", "From memory", "Homework",
)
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


def script(n, u, say, ask):
    from .agents import spoken_rule
    from .lesson_v2 import CHANNEL, Line, rule_phrase, word_then_sentence

    one, two = u.scenes
    learn = u.plan["kind"] == "learn"
    lead = lambda key: say(cue(key), 1.2)  # noqa: E731
    # A repetition has more old words in new sentences than their own chapter holds: the rest follows the words and the questions.
    more = [[x for p in ([] if learn else u.recall[KEPT + i :: 2]) for x in ask("Translate. " + p.gloss, p)] for i in (0, 1)]
    blocks = [
        [
            Line(f"Hello, and welcome to {CHANNEL}!", "welcome"), Line(f"This is lesson {n}.", "title"),
            Line("Today's story is " + u.scene + ".", "title"), Line("First just listen to the whole story.", "coach", optional=True),
        ],
        [lead("listen"), *(say(p, 0.8) for p in one)],
        [*(say(p, 0.8) for p in two), Line("What did you understand?", "coach", optional=True)],
        (word_then_sentence(u, say, ask) if u.new else []) + ([] if learn else [
            Line("Recall the meaning before the answer."), *(x for p in u.words if p not in u.new for x in ask("Recall. " + p.gloss, p)),
            *(x if not x.phrase else replace(x, style="context") for x in more[0]),
        ]),
        [Line("Now sentence by sentence."), *(x for p in one for x in (Line(p.gloss, "story", speaker="luna", optional=True), say(p, 4.5, slow=True)))],
    ]
    point = rule_phrase(u)
    blocks.append([
        *([Line("Listen to this word."), replace(say(point), style="key")] if point else []),
        Line(spoken_rule(u.rule), "coach"),
        *(x for p in u.examples for x in (Line(p.gloss), say(p, 4, slow=True))),
        Line("Now try the same pattern without reading."),
        *ask("Say it in Mandarin. " + u.examples[1].gloss, u.examples[1]),
    ])
    answers = [x for q, a in zip(u.questions[::2], u.questions[1::2], strict=True) for x in (say(q, 5, hidden=True), say(a))]
    blocks.append([lead("again"), *(say(p, 0.8) for p in one + two), lead("answer"), *answers, *more[1]])
    blocks.append([Line("Part two, sentence by sentence.", "story"), *(say(p, 4.5, slow=True) for p in two)])
    # Two sentences of each part, others in the next lesson.
    turn = n % 2
    blocks.append([lead("tell"), *(x for p in (one[turn], one[turn + 2], two[turn], two[turn + 2]) for x in ask(p.gloss, p))])
    blocks.append([Line("Old words in new sentences.", "coach"), *(x for p in (u.recall if learn else u.recall[:KEPT]) for x in ask("Translate. " + p.gloss, p)), *ask("Translate. " + u.examples[0].gloss, u.examples[0])])
    blocks.append([Line("One last time from memory.", "praise"), *ask("Translate. " + one[1 - turn].gloss, one[1 - turn]), Line("You told the whole story.", "praise", optional=True)])
    blocks.append([
        Line("Your homework. " + u.task, "coach"), Line("Keep practicing for the next lesson.", "story"),
        Line("Thanks for learning with us!", "welcome", optional=True),
    ])
    return blocks
