"""The order of a lesson written by the map (owner's decision, December 25): one talk from beginning to end,
then the other, then both together. Every lesson of the course is put together here, none has an order of its own.

Lessons of the models and released ones keep the old order of lesson_v2: a restored lesson must say the same lines.
"""

import re
from dataclasses import dataclass, replace

from . import steps, tale
from .punctuation import shown
from .lesson_v2 import CHANNEL, SMALL, Line, does, meaning, rule_phrase

SAY, REPEAT, LISTEN = "Say it in Chinese.", "Listen and repeat.", "Listen."
# The Chinese is slower for beginners (the owner found the first lesson too fast, December 25). 1 is the natural speed of
# the Google voice, about four syllables a second. The recording is slowed down, never the voice: see google_voice.speak.
PACE = {1: 0.8, 2: 0.86, 3: 0.92}
# A question of a talk that a learner can answer about himself: it starts with 你 or gives the speaker's own answer first.
OWN = re.compile("^(?:你好|请问)?(?:你(?:叫什么|喜欢|最喜欢|会|去过|每天|住|家|有伞|觉得|周末|几点)|我(?!也).*你呢)")
OTHERS = re.compile("[这那它他她了]|你.*我|新买|能赢|你家离|王芳|李明|安娜|汤姆")


OPENERS = frozenset("also still already all both just only again yet even then every each very most more much many still really once while when because if although".split())


@dataclass(frozen=True)
class Layout:
    parts: tuple  # name of the part and its steps
    words: tuple  # chapters that teach words
    repeat: tuple  # chapters of repeated lines: the first talk, the second, the examples
    talks: tuple  # where each talk is heard whole for the first time
    both: tuple = ()  # two characters stand here
    memory: int = 10  # answers without the text
    keys: int = 11  # the phrases to keep

    @property
    def titles(self):
        """Names of the twelve chapters, also shown under the video."""
        return tuple(step if not k else f"{name}: {step}" for k, (name, steps) in enumerate(self.parts) for step in steps)

    def place(self, i):
        """Number of the part, its name, its steps and the step of chapter i."""
        for k, (name, steps) in enumerate(self.parts):
            if i < len(steps):
                return k, name, steps, i
            i -= len(steps)
        raise ValueError("chapter")


TALKS = Layout(
    (("Today", ("Your plan",)),
     ("Part 1", ("Listen", "Words", "Repeat", "Speak")),
     ("Part 2", ("Listen", "Words", "Repeat", "Rule", "Speak")),
     ("Part 3", ("Remember", "Key phrases"))),
    words=(2, 6), repeat=(3, 7, 8), talks=(1, 5), both=(1, 4, 5, 9),
)
STORY = Layout(
    (("Today", ("Your plan",)),
     ("Part 1", ("Listen", "Words", "Beginning", "Ending")),
     ("Part 2", ("Listen again", "Questions", "Rule")),
     ("Part 3", ("Old words", "Tell it", "Remember", "Key words"))),
    words=(2,), repeat=(3, 4, 7), talks=(1, 1),
)


def of(plan):
    """How the lesson of this plan is laid out, None for the old order."""
    return None if not plan or plan.get("method") != 2 else STORY if tale.told(plan) else TALKS


def goals(u):
    """What the learner will be able to do, for the first screen and the names of the two parts."""
    if tale.told(u.plan):
        return ("Listen to a story", "Answer questions about it", "Tell the story yourself")
    return tuple(g[0].upper() + g[1:] for g in (re.sub(r"\bthe other\b(?! \w+ is\b)", "someone", x) for x in u.plan["goals"][:2]))


def keys(u):
    """What stays on the last screen: a question and its answer from each talk, or the words of a story."""
    if tale.told(u.plan):
        return tuple((u.new or u.words)[:4])
    return (*u.scenes[0][:2], *u.scenes[1][:2])


def hello():
    """The first word of the whole course. The lesson teaches its two characters one by one."""
    return tale.phrases([("你好", "Hello!")])[0]


def four_tones():
    """One syllable in the four tones. Only the first lesson of the course explains them."""
    return tale.phrases([("妈", "mom"), ("麻", "numb"), ("马", "horse"), ("骂", "scold")])


def cues(u):
    if tale.told(u.plan):
        return tuple(map(tale.cue, tale.CUES))
    return (*four_tones(), hello()) if not u.review else ()


MEN, WOMEN = ("李明", "汤姆"), ("王芳", "安娜")


def hers(scene):
    """The lines of a talk that the woman says. A name tells who speaks: 我叫王芳 is said by her,
    王芳，你好吗 is said to her. Without a name the second one is the woman."""
    own = lambda z, p: re.search("我(?:叫|是)" + z, p.hanzi)  # noqa: E731
    called = lambda z, p: re.match(z + "，|.*，" + z + "[。？！]?$", shown(p))  # noqa: E731
    for says, other in ((own, 0), (called, 1)):
        for k, p in enumerate(scene):
            for z in MEN + WOMEN:
                if says(z, p):
                    return tuple(scene[(k + other + (z in MEN)) % 2 :: 2])
    return tuple(scene[1::2])


def names(u):
    """Who speaks, when the talks name both people."""
    from .starter import NAMES

    said = "".join(p.hanzi for p in u.scenes[0] + u.scenes[1])
    found = [e for z, e in sorted(NAMES.items(), key=lambda x: said.find(x[0])) if z in said]
    # One name alone sounds as if somebody were forgotten.
    return " and ".join(found) if len(found) > 1 else ""


def explanation(p, index):
    if p.hanzi == "很" and p.gloss == "linking word":
        return "Use this before an adjective to describe how you feel."
    if p.hanzi == "叫" and p.gloss == "be called":
        return "Use this word to introduce yourself by name."
    text = meaning(p, True)
    if does(p.gloss):
        return text
    lead = ("This word means", "Here it means", "In English, that's")[index % 3]
    return text.replace("This word means", lead, 1)


def teach(u, fresh, say, names):
    """Each new word alone, then the sentence that uses it. fresh: groups of words with their sentence."""
    out = []
    position = 0
    for words, sentence in fresh:
        waiting = dict(names.get(sentence, {}))
        for p in sorted(words, key=lambda p: (steps.place(p.hanzi, sentence.hanzi, [w.hanzi for w in words]), len(p.hanzi))):
            # Everything is explained in the order in which the sentence says it, the names too.
            for z in [z for z in waiting if sentence.hanzi.index(z) < sentence.hanzi.index(p.hanzi)]:
                out += waiting.pop(z)
            out += [Line(explanation(p, position), "answer", speaker="luna", card=p), *by_parts(p, say)]
            position += 1
            small = steps.beside(p, (sentence, *u.sentences)) if steps.light(p) else None
            # 呢 is heard once, then said where it lives: 你呢.
            out += [step(p, p, say, "part"), step(small, p, say, "part"), step(small, p, say)] if small else [say(p, 4, slow=True)]
        out += [x for row in waiting.values() for x in row]
        out += [Line(sentence.gloss, "story", speaker="luna"), replace(say(sentence), style="context")]
    return out


def step(p, whole, say, style="step"):
    return replace(say(p, 0.8 if style == "part" else 4), style=style, of=whole)


def by_parts(p, say):
    """什, 么, and only then 什么."""
    return [step(c, p, say, "part") for c in steps.characters(p)]


def vague(p):
    """also, still, arrive or until, to be called: such a translation says little without a sentence."""
    gloss = p.gloss.lower()
    return not does(p.gloss) and (gloss.split()[-1] in SMALL | OPENERS or gloss.startswith("be ") or " or " in gloss or "," in gloss)


def within(p, talk, ask):
    """The question about one word. A vague one comes with the line of the talk: the word for “also”, as in “I'm tired too”."""
    home = min((s for s in talk if p.hanzi in s.hanzi), key=lambda s: len(s.gloss), default=None)
    question, *answer = ask(p)
    if home and vague(p) and len(home.gloss) <= 60:
        question = replace(question, text=f"{question.text[:-1]}, as in “{home.gloss.rstrip('.')}”{'' if home.gloss[-1] in '?!' else '.'}")
    return [question, *answer]


def recall(new, talk, ask, limit, *, compact=False):
    """Up to two questions in the order of the talk. A short sentence is easier to answer than a bare "To be called."."""
    # Long sentences also return during role play and the final recall.
    asked, count = [], 2
    if compact or sum(len(p.hanzi) for p in talk) >= (36 if len(talk) == 4 else 120):
        count = 1
    for p in new:
        if does(p.gloss) or len(asked) == count or any(p.hanzi in x.hanzi for x in asked):
            continue
        short = min((s for s in talk if p.hanzi in s.hanzi and len(s.hanzi) <= limit), key=lambda s: len(s.hanzi), default=None)
        asked.append(short or p)
    asked.sort(key=lambda p: next(k for k, s in enumerate([*talk, p]) if p.hanzi in s.hanzi))
    return [x for p in asked for x in ([] if p is not asked[0] else [Line(SAY)]) + [replace(x, style="context") if x.phrase and p in talk else x for x in (ask(p) if p in talk else within(p, talk, ask))]]


def climb(u, scene, lines, say, *, bridge=False):
    """A short piece first, then the whole line: up to six steps for beginners, later one for the longest line of a talk and two in each half of a story."""
    row, said = lines(scene), set()
    if u.plan["level"] == 1:
        # The steps of the first talk are counted before those of the second.
        made = {p: steps.build(p, said) for talk in u.scenes for p in talk}
    elif bridge:
        made = {p: steps.half(p) for p in scene if len(p.hanzi) >= 10 or p in steps.longest(scene, 2)}
    else:
        made = {p: steps.half(p) for p in steps.longest(scene, 2 if tale.told(u.plan) and len(u.recall) <= 7 else 1)}
    return [x for k, p in enumerate(scene) for x in (row[2 * k], *(step(s, p, say) for s in made.get(p, ())), row[2 * k + 1])]


def met(n, talk, talks, say):
    """{sentence: {name: lines about it}} for the names that are heard here for the first time in the course"""
    from .starter import NAMES

    out = {}
    for z in steps.MEET.get(n, ()):
        home = next((s for t in talks for s in t if z in s.hanzi), None)
        if home in talk:
            p = steps.piece(home, z, NAMES[z])
            out.setdefault(home, {})[z] = [Line(f"This is a name, {p.gloss}.", "answer", speaker="luna", card=p), *by_parts(p, say), step(p, p, say, "name")]
    return out


def vocabulary(n, u, talks, say, ask):
    """The words of each part. A word belongs to the talk that says it first."""
    from .starter import groups

    known = [p for p in u.words if p not in u.new]
    parts = [[] for _ in talks]
    owner = lambda sentence: next((k for k, talk in enumerate(talks) if sentence in talk), len(talks) - 1)  # noqa: E731
    for fresh, sentence in groups(u.new, u.sentences) if u.new else []:
        parts[owner(sentence)].append((fresh, sentence))
    if not u.review and parts[0]:
        # 好 is explained next to 你, in the greeting the learner has just said.
        early = [p for part in parts for words, _ in part for p in words if p.hanzi in hello().hanzi]
        parts = [[(w, s) for words, s in part if (w := [p for p in words if p not in early])] for part in parts]
        parts[0][0] = (early + parts[0][0][0], parts[0][0][1])
    out = []
    for k, talk in enumerate(talks):
        old = [p for p in known if next((j for j, t in enumerate(talks) if any(p.hanzi in s.hanzi for s in t)), len(talks) - 1) == k]
        block = [Line("Words you will need. Listen and repeat each word.")] if parts[k] or old else [Line("You know every word here.")]
        names = met(n, talk, talks, say)
        homes = {s for _, s in parts[k]}
        rows = parts[k] + [([], s) for s in names if s not in homes]
        rows.sort(key=lambda row: talk.index(row[1]) if row[1] in talk else len(talk))
        block += teach(u, rows, say, names)
        asked = recall(
            [p for words, _ in parts[k] for p in words], talk, ask,
            6 if u.plan["level"] == 1 else 10, compact=len(u.new) >= 10 and bool(u.review),
        )
        # Only previously taught words may be tested before today's repetition.
        block += ([] if not old else [Line(SAY)]) + [x for p in old for x in within(p, talk, ask)]
        if not parts[k] and not old:
            asked = [Line(SAY)] + [x if not x.phrase else replace(x, style="context") for x in ask(talk[3])]
        out.append((block, asked))
    return out


def rule_text(u, point):
    """Explain the actual examples. Two lessons deliberately contrast constructions."""
    from .agents import spoken_rule

    if not point:
        return spoken_rule(u.rule)
    word = point.hanzi
    examples = [p.hanzi for p in u.examples]
    if not any(word in text for text in examples):
        raise ValueError("rule missing from examples")
    if word == "很" and all(word in text for text in examples):
        return "With adjectives, Chinese needs no form of 'to be'. Here this adverb is often untranslated; with emphasis it can mean “very”."
    if word == "不" and "没有" in examples[1] and word not in examples[1]:
        return "Use this before a verb. To say you don't have something, listen for a different negative."
    if word == "在" and "有" in examples[1] and word not in examples[1]:
        return "First locate a known object. Then listen for how to say what exists in a place."
    if not all(word in text for text in examples):
        raise ValueError("contrast needs explanation")
    return spoken_rule(u.rule)


def tone_tip(scene):
    """Point to an actual change on a short card, respecting pauses and three-tone groups."""
    from .punctuation import clauses
    from .tones import pronounced, tone

    for p in scene:
        syllables = p.pinyin.split()
        offset = 0
        for part, _ in clauses(shown(p)):
            row = syllables[offset:offset + len(part)]
            offset += len(part)
            sounds = pronounced(" ".join(row), part)
            base = [tone(s) for s in row]
            for i in range(len(row) - 1):
                if sounds[i] != 2:
                    continue
                if row[i] == "bù" and part[i] == "不" and base[i+1] == 4:
                    return Line("Before a fourth tone, the negative here changes from falling to rising.", "coach", card=p)
                if (base[i:i+2] == [3, 3] and (not i or base[i-1] != 3)
                        and base[i+2:i+3] != [3]):
                    return Line("With two third tones together, the first becomes a rising second tone.", "coach", card=p)


def grammar_card(u, point):
    """Show the actual construction on the existing card, never invent a Mandarin example."""
    if not point:
        return None, ""
    word = point.hanzi
    for p in sorted(u.examples, key=lambda x: len(x.hanzi)):
        if p.hanzi.count(word) != 1:
            continue
        before, after = p.hanzi.split(word, 1)
        if word == "很" and before in ("我", "你", "他", "她", "王芳", "李明") and after in ("好", "累", "忙"):
            subject = {"我": "I", "你": "you", "他": "he", "她": "she", "王芳": "Wang Fang", "李明": "Li Ming"}[before]
            adjective = {"好": "well", "累": "tired", "忙": "busy"}[after]
            return p, f"{before} ({subject}) + 很 (degree adverb) + {after} ({adjective})"
        if before or after:
            # Keep the existing Chinese example, with the actual word order, rather than a guessed grammatical parse.
            chunks = " + ".join(z for z in (before, "[" + word + "]", after) if z)
            if len(chunks) <= 35:
                return p, "Pattern: " + chunks + "  |  Focus: " + word
    # Ambiguous examples still get the approved explanation on the original card.
    return point, ""


def rule(u, say, ask):
    point = rule_phrase(u)
    out = []
    if point:
        # The rule is met in a line the learner already says.
        line = next((p for p in u.scenes[1] + u.scenes[0] if point.hanzi in p.hanzi), None)
        out = [Line("One rule from the talk." if not tale.told(u.plan) else "One rule from the story.")]
        out += [say(line)] if line else []
        out += [Line("Listen to this word."), replace(say(point), style="key")]
    card, note = grammar_card(u, point)
    out.append(Line(rule_text(u, point), "coach", card=card, hint=note))
    return out + [x for p in u.examples for x in (Line(p.gloss, "story", speaker="luna"), say(p, 4, slow=True))] + [Line(SAY)] + ask(u.examples[1])


def warm_up(u, say, ask):
    """Old words come first, before anything new."""
    if not u.review:
        first = hello()
        moves = ("The first tone stays high.", "The second tone rises.", "The third tone is low.", "The fourth tone falls.")
        return [
            Line("Almost every Chinese syllable has a tone. Another tone makes another word."), Line(REPEAT),
            *(x for text, p in zip(moves, four_tones(), strict=True) for x in (Line(text, "coach", card=p), say(p, 4))),
            Line("Now say hello.", "answer", speaker="luna", card=first), say(first), tone_tip([first]), Line(REPEAT), say(first, 4.5),
        ], ()
    drill = tale.tone_drill(u, say, lambda text, p: ask(p)) if u.plan["level"] == 1 else None
    if drill:
        return [Line("First, some old words. " + SAY), *drill, *(x for p in u.review[3:] for x in ask(p))], ()
    if u.recall:
        # Only the weeks that bring words back have more than three of them.
        return [Line("First, old words in new sentences. " + SAY), *(x for p in u.recall[:4] for x in ask(p))], u.recall[4:]
    return [Line("First, some old words. " + SAY), *(x for p in u.review for x in ask(p))], ()


def training(level, n):
    """Normal speed, repeat speed and extra rest in tenths of a second."""
    pace = PACE.get(level, 1)
    if level == 4 and 323 <= n <= 336:
        fraction = (n-323)/13
        return round(.92+.08*fraction, 5), round(.644+.176*fraction, 5), 0
    if level == 5 and 624 <= n <= 644:
        fraction = (n-624)/20
        return round(.92+.08*fraction, 5), round(.74+.08*fraction, 5), round(10*(1-fraction))
    return pace, round(pace*(.7 if pace < 1 else .82), 5), 0


def next_lesson(n):
    from .written import lessons
    from .catalogue_lock import SHA256, fingerprint

    row = lessons().get(n + 1)
    if row is None:
        if n != len(SHA256):
            raise ValueError("missing next lesson")
        return "You finished the course! Tell a favorite story from memory."
    if row["number"] != n + 1 or fingerprint(row) != SHA256[n]:
        raise ValueError("unverified next lesson")
    title = row["title"].rstrip(".")
    return "Next time, " + title + ("" if title.endswith(("?", "!")) else ".")


def script(n, u, say, ask_):
    def ask(p):
        gloss = ("to " if p.gloss.startswith("be ") else "") + p.gloss
        if gloss[-1] not in ".!?":
            # "To be called." is no question. The voice makes a pause before the quotation marks.
            return ask_(f"The word for “{gloss}”.", p)
        return ask_(gloss[0].upper() + gloss[1:] + ("" if gloss[-1] in ".!?" else "."), p)

    lines = lambda scene: [x for p in scene for x in (Line(p.gloss, "story", speaker="luna"), say(p, 4.5, slow=True))]  # noqa: E731
    build = story if tale.told(u.plan) else talks
    aims = goals(u)
    narrative = tale.told(u.plan)
    hook = "Can you retell this story?" if narrative else "Can you take both roles?"
    if n == 1:
        hook = "Ready for your first conversation?"
    opening = [
        Line(f"Hi, welcome to {CHANNEL}! {hook}", "welcome"),
        Line(f"This is lesson {n}.", "title"),
        Line(("Today's story is " if tale.told(u.plan) else "Today's topic is ") + u.scene + ("" if u.scene[-1] in "?!" else "."), "title"),
        *(Line(f"{word}, {g[0].lower()}{g[1:]}.", "plan") for word, g in zip(("First", "Second", "Third"), aims)),
    ]
    challenge = ("What would you have done differently?" if narrative else
                 "Introduce yourself and say how you feel." if n == 1 else
                 "Choose a line and adapt it to your life." if u.plan["level"] < 3 else
                 "Give a different reply to one of the speakers.")
    closing = [
        Line("You retold a story." if narrative else
             "You introduced yourself and asked how someone feels." if n == 1 else
             "You practiced both roles."),
        Line(challenge, "question", 5),
        Line("Key words." if narrative else "Take these phrases with you.", "recap"),
        *(replace(say(p), style="recap") for p in keys(u)),
        Line(f"Your homework{'' if 'Chinese' in u.task else ', in Chinese'}. {u.task}.", "coach"),
        Line("Record it, listen back and try again."),
        Line(next_lesson(n), "coach"), Line("Well done!", "welcome"),
    ]
    first, middle = build(n, u, say, ask, lines, aims)
    if n == 1:
        opening += [
            Line("Don't worry about memorizing everything. Just listen and repeat."),
            Line("Chinese uses characters. Pinyin, the letters below them, shows pronunciation. The marks show tones; colors show the tones you hear."),
        ]
        # Explain the unmarked syllables before the first dialogue, after the four-tone demonstration.
        first = [*first, Line("A syllable marked LIGHT has a neutral tone. Say it briefly and lightly.")]
    blocks = [opening + list(first), *middle, closing]
    if n > 1:
        tip = tone_tip(u.sentences)
        if tip:
            section = next(i for i in of(u.plan).repeat if any(x.phrase == tip.card for x in blocks[i]))
            index = next(j for j, x in enumerate(blocks[section]) if x.phrase == tip.card)
            while index and blocks[section][index-1].style == "step":
                index -= 1
            # Long cards use both rows for the text. Show the explanation separately.
            if len(tip.card.hanzi) > 9:
                tip = replace(tip, card=None)
            blocks[section].insert(max(1, index - 1), tip)
    woman = () if tale.told(u.plan) else hers(u.scenes[0]) + hers(u.scenes[1])
    pace, repeat, rest = training(u.plan["level"], n)
    return [[replace(x, pace=pace, repeat_pace=repeat, extra_rest=rest if len(x.text) >= 8 else 0,
                     woman=x.phrase in woman, speaker="luna" if x.phrase in woman else "orpheus")
             if x.phrase else x for x in b] for b in blocks]


def talks(n, u, say, ask, lines, aims):
    one, two = u.scenes
    heard = lambda scene: [say(p) for p in scene]  # noqa: E731
    first, rest = warm_up(u, say, ask)
    (v1, q1), (v2, q2) = vocabulary(n, u, u.scenes, say, ask)
    both = names(u)

    def role(scene, turn):
        # The other part is heard, the learner's own is asked.
        return [x for k, p in enumerate(scene) for x in (ask(p) if k % 2 == turn else [say(p)])]

    def again(scene):
        """The whole talk once more, now that every line is known, and a question the learner answers for himself."""
        own = next((p for p in scene if OWN.search(p.hanzi) and shown(p).endswith("？") and not OTHERS.search(p.hanzi)), None)
        replay = [Line("Listen again."), *heard(scene)]
        if own:
            replay.extend([Line("Now answer for yourself.", "coach"),
                           replace(say(own, 5), hint=steps.hint(own, scene, level=u.plan["level"], known=u.approved))])
        elif scene == two:
            replay.append(Line("Which line would you use yourself?", "question", 5))
        return replay

    return first, [
        [Line(f"Part one. {aims[0]}.", "story"), *([Line(f"You will hear {both}.", "story")] if both else []), Line("Listen for the opening line."), *heard(one)],
        v1,
        [Line(REPEAT), *climb(u, one, lines, say), *q1],
        [Line("Now you answer. " + SAY, "coach"), *role(one, 1), *again(one)],
        [Line(f"Part two. {aims[1]}.", "story"), Line("Both speakers are tired. Listen for their suggestion." if n == 1 else "Listen for the reply."), *heard(two)],
        v2,
        [Line(REPEAT), *climb(u, two, lines, say), *q2],
        rule(u, say, ask),
        [Line("Now you speak first. " + SAY, "coach"), *role(two, 0), *again(two)],
        [
            Line("Part three. Everything together, without the text.", "coach"),
            *(x for p in (one[1], two[2]) for x in (Line("Listen. What does it mean?", "coach"), say(p, 5, hidden=True), Line(p.gloss, "answer", speaker="luna"))),
            # The lines of the talks that the learner has only repeated so far.
            Line(SAY),
            *(x for p in (one[0], one[2], two[1], two[3], *rest) for x in ask(p)),
        ],
    ]


def story(n, u, say, ask, lines, aims):
    one, two = u.scenes
    lead = lambda key: say(tale.cue(key), 1.2)  # noqa: E731
    whole = [say(p, 0.8) for p in one + two]
    answers = [x for q, a in zip(u.questions[::2], u.questions[1::2], strict=True) for x in (say(q, 5, hidden=True), say(a))]
    turn = n % 2  # two sentences of each half, others in the next lesson
    kept = 7
    (words, quiz), = vocabulary(n, u, (one + two,), say, ask)
    return (), [
        [Line("Part one. Find the main idea.", "story"), lead("listen"), *whole],
        words,
        [Line("Repeat the beginning."), *climb(u, one, lines, say, bridge=624 <= n <= 644)],
        [Line("Repeat the ending."), *climb(u, two, lines, say, bridge=624 <= n <= 644)],
        [Line("Part two.", "story"), lead("again"), *whole],
        [*quiz, lead("answer"), *answers],
        rule(u, say, ask),
        [Line("Part three. Use familiar words. " + SAY, "coach"), *(x for p in u.recall[:kept] for x in ask(p))],
        [lead("tell"), *(x for p in (one[turn], one[turn + 2], two[turn], two[turn + 2]) for x in ask(p))],
        [Line("From memory. " + SAY, "coach"), *(x for p in (one[1 - turn], two[1 - turn], *u.recall[kept:]) for x in ask(p))],
    ]
