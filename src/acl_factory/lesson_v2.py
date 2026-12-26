"""Curriculum-grounded scripts. Numbers in the timeline are seconds."""

from dataclasses import dataclass, replace

from .curriculum import Phrase
from .starter import groups
from .pathway import lesson_at
from .studio import course as course

CHANNEL = "Mandarin Minutes"
TITLES = (
    "Welcome",
    "First conversation",
    "Quick review",
    "Key vocabulary",
    "Useful phrases",
    "Grammar in action",
    "Listening",
    "In the scene",
    "Your turn",
    "Final challenge",
    "Recap",
    "Homework",
)
ENDS = (15, 40, 70, 190, 260, 320, 390, 450, 510, 560, 585, 600)


@dataclass(frozen=True)
class Line:
    text: str
    style: str = "explain"
    gap: float = 1.2
    phrase: object = None
    hidden: bool = False
    optional: bool = False
    speaker: str = "orpheus"
    echo: int = 0
    woman: bool = False  # the second Chinese voice, in the talks of written lessons
    pace: float = 0  # speed of the Chinese voice in a written lesson, 0 is the old speed
    card: object = None  # the word on the screen while the English voice explains it
    of: object = None  # the word or the sentence that a small step belongs to, see steps.py
    repeat_pace: float = 0  # absolute speed during a level transition
    extra_rest: int = 0  # tenths after a repetition
    hint: str = ""  # the beginning of the learner's own answer on the screen


SAME = "Match the same tone on this new sound."
FIRST = (
    "Start high and level. Keep the first syllable steady.",
    "Start with a rising tone. Let the pitch climb.",
    "Start low. Avoid turning that first sound into a high flat note.",
    "Start high and drop your pitch sharply on the first syllable.",
)
# All advice about tones, the last two only in released lessons. It follows the reading of a word, which may be corrected later.
TIPS = frozenset((
    *FIRST, SAME, "Keep the last syllable light and short.", "The first syllable rises before a falling tone.",
    "Two third tones meet here. Let the first rise and keep the second low.", "Keep this syllable light and short.",
    "Let the first syllable rise.", "Drop the pitch on the first syllable.",
))


# What a grammar word does. Its short gloss is for the screen, read aloud it is a scrap.
DOES = {
    "question ending": "turns a sentence into a question",
    "suggestion ending": "turns a sentence into a suggestion",
    "and what about": "asks the same question back",
    "change or completion": "shows that something is done or has changed",
    "belonging to": "shows who something belongs to",
    "or in a question": "means or inside a question",
    "marks first, second": "turns a number into first, second and so on",
    "shows feeling": "adds feeling to a sentence",
    "particle, as you know": "shows that something is obvious",
    "counting word": "counts people and things",
    "counting word for family": "counts the people in a family",
    "polite counting word": "counts people in a polite way",
    "makes people plural": "makes a word for people plural",
    "linking word": "links a person and a feeling",
}
SMALL = frozenset(
    "i you he she it we us they not or and but if so too as is are am be why how of to from by for with at in on about than the a".split()
)


def does(gloss):
    return DOES.get(gloss) or ("counts " + gloss.removeprefix("counting word for ") if gloss.startswith("counting word for ") else None)


def meaning(p, whole=False):
    """The translation of a word as a teacher says it. whole: no scraps such as "Question ending." or "Look for."."""
    gloss = p.gloss.rstrip(".!?")
    if whole and does(p.gloss):
        return f"This word {does(p.gloss)}."
    if whole:
        # Every word of a written lesson is explained in the same way. The voice makes a pause before the quotation marks,
        # see directed.breathe.
        return "This word means “" + ("to " if gloss.startswith("be ") else "") + gloss + "”."
    return gloss[0].upper() + gloss[1:] + "."


def tone(p):
    from .tones import MARKS as marks

    tones = [i for c in p.pinyin for i, m in enumerate(marks) if c in m]
    if (
        len(p.pinyin.split()) == 2
        and len(tones) == 1
        and not any(c in m for m in marks for c in p.pinyin.split()[1])
    ):
        return "Keep the last syllable light and short."
    if len(p.hanzi) == 2 and len(tones) == 1 and len(p.pinyin.split()) == 1:
        return "Keep the last syllable light and short."
    if p.hanzi[0] == "不" and p.pinyin.startswith(("bú ", "bù ")) and tones[1:2] == [3]:
        return "The first syllable rises before a falling tone."
    if tones[:2] == [2, 2]:
        return "Two third tones meet here. Let the first rise and keep the second low."
    if not tones or not any(c in m for m in marks for c in p.pinyin.split()[0]):
        return "Keep this syllable light and short."
    return FIRST[tones[0]]


def teaching_pairs(blocks, chapters=(3, 4, 5, 7)):
    # Choose quiz items before adding deliberate second hearings.
    for i in chapters:
        result = []
        for line in blocks[i]:
            if line.style == "slow" and line.phrase:
                result.extend(
                    [
                        replace(line, style="model", gap=0.8, echo=1),
                        replace(line, echo=2),
                    ]
                )
            else:
                result.append(line)
        blocks[i] = result


def word_then_sentence(u, say, ask):
    """Explain each new word alone, then play the full sentence that uses it."""
    out = [Line("New words first, then the whole sentence.")]
    for fresh, sentence in groups(u.new, u.sentences):
        for p in fresh:
            out += [Line(meaning(p), "answer", speaker="luna"), say(p, 4, slow=True)]
        out += [
            # The translation stays on the screen. Ten words in ten sentences leave no time to say them all.
            Line(sentence.gloss, "story", speaker="luna", optional=True),
            replace(say(sentence), style="context"),
        ]
    # Fewer than six words leave time to recall them at once.
    for p in u.new[: 2 * max(0, 6 - len(u.new))]:
        out += ask("What was this? " + p.gloss, p)
    return out


def rule_phrase(u):
    """The Chinese word a grammar rule is about, or None for an older rule."""
    from .agents import reading, rule_word
    from .starter import GLOSS

    z = rule_word(u.rule)
    if not z:
        return None
    ready = {p.hanzi: p for p in u.approved}
    return ready.get(z) or Phrase(z, reading(z), GLOSS.get(z, "key word"))


def lesson_script(n, u, *, paired=True):
    from .agents import spoken_rule

    first, second = u.scenes
    topic = u.scene if u.plan else lesson_at(n).topic
    context, responses = list(first), list(second)
    copy = {
        "scene": u.scene,
        "grammar": u.rule,
        "homework": u.task,
        "warmup": "Quick review.",
        "pitch": "Listen for the change in pitch.",
        "echo": "Listen, then try the full line.",
        "listening": "Give the English meaning before the answer.",
        "dialogue": "Listen to the second conversation.",
        "bridge": "Now take the other part.",
        "mix": "Join the first conversation.",
        "quiz_a": "Translate. " + u.examples[0].gloss,
        "quiz_b": "Now translate. " + u.examples[1].gloss,
        "coach": "One last time from memory.",
        "goodbye": "Thanks for learning with us!",
    }
    blocks = [[] for _ in TITLES]

    def say(p, gap=1.6, *, slow=False, hidden=False, mia=False):
        return Line(
            p.hanzi,
            "slow" if slow else "model",
            gap,
            p,
            hidden,
            speaker="luna" if mia else "orpheus",
        )

    from . import order

    method = bool(order.of(u.plan))

    def ask(text, p):
        if method and does(p.gloss):
            text = f"The word that {does(p.gloss)}."
        return [Line(text, "question", 4.5, speaker="luna"), say(p)]

    def translate(p):
        return ask("Say it in Mandarin. " + p.gloss, p)

    if layout := order.of(u.plan):
        blocks = order.script(n, u, say, ask)
        teaching_pairs(blocks, layout.repeat + layout.words)
        from .script_qa import audit

        audit(n, blocks, u, paired=paired)
        return blocks

    def exchange(scene):
        return [say(p, mia=j % 2 == 1) for j, p in enumerate(scene)]

    def extra(text):
        return Line(text, "coach", optional=True)

    blocks[0] = [
        Line(f"Hello, and welcome to {CHANNEL}!", "welcome"),
        Line(f"This is lesson {n}.", "title"),
        Line("Today's topic is " + topic + ".", "title"),
        extra("Listen for the key idea."),
    ]
    blocks[1] = [
        Line(("Listen for the main idea." if u.plan else copy["scene"]), "story"),
        *exchange(first),
        extra("Which words did you recognize?"),
    ]
    if u.review:
        blocks[2] = [
            Line(
                copy["warmup"]
                if u.plan and len(u.review) >= 3
                else copy["warmup"] + " Recall earlier lessons."
            )
        ]
        for j, p in enumerate(u.review[:3]):
            blocks[2].extend(
                ask("Translate. " + p.gloss, p)
                if j < 2 or u.plan
                else [
                    say(p),
                    Line(p.gloss.rstrip(".!?") + ".", "answer", speaker="luna"),
                ]
            )
    else:
        warm = [q for q in u.words if q.hanzi not in {x.hanzi for x in u.sentences}]
        blocks[2] = [
            Line(copy["warmup"]),
            Line("Listen first, then copy the sound."),
            say(warm[0], 4),
            Line(tone(warm[0])),
            say(warm[2], 4),
            Line("Compare those two sounds."),
        ]
    revisiting = u.plan and u.plan["kind"] != "learn"
    blocks[3] = [
        Line("Recall the meaning before the answer." if revisiting else copy["pitch"])
    ]
    previous_tip = None
    for j, p in enumerate(p for p in u.words if not (revisiting and p in u.new)):
        if revisiting:
            blocks[3] += ask("Recall. " + p.gloss, p)
        else:
            blocks[3] += [
                Line(
                    meaning(p),
                    "answer",
                    speaker="luna",
                ),
                say(p, 4.5, slow=True),
            ]
        if j < 4 and p.hanzi not in {x.hanzi for x in u.sentences}:
            tip = tone(p)
            blocks[3] += [
                Line(
                    tip
                    if tip != previous_tip
                    else SAME,
                    "coach",
                ),
                say(p),
            ]
            previous_tip = tip
    blocks[4] = [Line(copy["echo"])]
    for p in first:
        blocks[4] += [Line(p.gloss, "story", speaker="luna"), say(p, 4.5, slow=True)]
    isolated = {q.hanzi for q in u.words + u.review}
    full = [q for q in first if q.hanzi not in isolated]
    blocks[4] += translate(full[0]) + translate(full[-1])
    point = rule_phrase(u)
    # The Chinese voice says the word, then the English voice explains it.
    blocks[5] = [Line("Listen to this word."), replace(say(point), style="key")] if point else []
    blocks[5].append(Line(spoken_rule(u.rule), "coach"))
    for p in u.examples:
        blocks[5] += [Line(p.gloss), say(p, 4, slow=True)]
    blocks[5] += [
        Line("Now try the same pattern without reading."),
        *translate(u.examples[1]),
        *translate(u.examples[0]),
        extra("Notice which part of the sentence changed."),
    ]
    # Reserve two hearings per listening word, then two full sentences.
    from collections import Counter

    used = Counter(x.text for block in blocks for x in block if x.phrase)
    # A beginner may hear a word five times, see script_qa.audit. Two hearings are added here.
    most = 3 if u.plan and u.plan.get("closed") else 2
    samples = sorted(
        (
            p
            for p in u.words
            if p.hanzi not in {q.hanzi for q in u.sentences} and used[p.hanzi] <= most
        ),
        key=lambda p: used[p.hanzi],
    )
    blocks[6] = [Line(copy["listening"])]
    if len(samples) < 3:
        raise ValueError("three new words must be heard only inside longer sentences")
    for p in samples[:3]:
        blocks[6] += [
            say(p, 5, hidden=True),
            Line(
                meaning(p),
                "answer",
                speaker="luna",
            ),
            say(p),
        ]
    blocks[6].append(Line("Now listen for two complete sentences."))
    for p in u.examples:
        blocks[6] += [say(p, 5, hidden=True), Line(p.gloss, "answer", speaker="luna")]
    blocks[7] = [
        Line(copy["dialogue"], "story"),
        *exchange(second),
        Line("Now echo each line in context."),
    ]
    for p in second:
        blocks[7] += [Line(p.gloss, "answer", speaker="luna"), say(p, 4.5, slow=True)]
    blocks[8] = [Line(copy["mix"]), Line("Take the second part. Wait for the cue.")]
    for j, scene in enumerate(u.scenes):
        if j:
            blocks[8].append(Line(copy["bridge"] + " Speak first this time.", "coach"))
        for k, p in enumerate(scene):
            blocks[8].extend(
                ask(p.gloss, p) if k % 2 != j else [say(p, mia=bool(k % 2))]
            )
    used = Counter(x.text for block in blocks for x in block if x.phrase)
    pool = [p for p in responses + context + list(u.words) if used[p.hanzi] < 4]
    if u.plan and u.plan.get("policy") == 152:
        pool = [p for p in pool if p.hanzi not in {r.hanzi for r in u.review}]
    picks = list(u.review[3:7]) + list({p.hanzi: p for p in pool}.values())
    blocks[9] = [
        Line("Four answers, no hints.", "coach"),
        *ask(copy["quiz_a"], u.examples[0]),
        *translate(picks[0]),
        *ask(copy["quiz_b"], u.examples[1]),
        *translate(picks[1]),
    ]
    blocks[10] = [
        Line(copy["coach"], "praise"),
        *ask("Translate. " + picks[2].gloss, picks[2]),
        *ask("Translate. " + picks[3].gloss, picks[3]),
        extra("Try personalizing one answer."),
    ]
    blocks[11] = [
        Line("Your homework. " + copy["homework"], "coach"),
        Line(
            (
                "Keep practicing for the next lesson."
                if u.plan
                else "Next up. " + lesson_at(n + 1).topic + "."
            ),
            "story",
        ),
        Line(copy["goodbye"], "welcome", optional=True),
    ]
    if u.plan:
        if u.plan["kind"] == "assessment":
            blocks[8][0] = Line("Test yourself without hints.")
            blocks[9][0] = Line("Final check. Count your correct answers.")
        if u.plan["kind"] == "practice":
            blocks[8][0] = Line("Practice both roles from memory.")
    from .script_qa import audit

    if paired:
        # The old tone tips already contained a third, isolated demonstration.
        if not revisiting:
            blocks[3] = [
                line
                for line in blocks[3]
                if not (line.phrase and line.style == "model")
            ]
        blocks[7][5] = replace(blocks[7][5], optional=True)
        if u.plan and u.plan.get("closed") and not revisiting:
            blocks[3] = word_then_sentence(u, say, ask)
        elif revisiting and u.new:
            blocks[3] = word_then_sentence(u, say, ask) + blocks[3]
        teaching_pairs(blocks)
    audit(n, blocks, u, paired=paired)
    return blocks
