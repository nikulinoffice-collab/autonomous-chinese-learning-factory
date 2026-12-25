"""How a complete beginner's course grows, and the known-words rule.

No topic is written here. The factory invents every topic, title, dialogue and task.
The code only holds the level: which simple words are open now, their checked
translations, how long a turn may be, and which grammar facts are true.

The word list is only a start. When it is used up, the factory keeps going and picks
its own new words. The known-words rule and the independent review still hold.
"""

import re

from . import course_map, hsk

# New words of one lesson. The writer is asked for LEAST to ASKED and tends to take a few more,
# so up to MOST are accepted instead of writing both talks again.
LEAST, ASKED, MOST = 6, 8, 12
UNSAID = 2  # words that no line of the talks has. The check of the lesson allows as many, the examples of the rule bring them.
# A written lesson from HSK 4 on may bring fewer, so that the old words come back more often.
WORDS = range(4, MOST + 1)


def wanted(plan):
    """A model is still asked for six: only the lessons written ahead spread their words over the course."""
    return WORDS if plan and plan.get("method") == 2 else range(LEAST, MOST + 1)


# Everyday beginner words, easiest first. A lesson may choose from the first open ones,
# so numbers and shopping cannot appear before a greeting.
POOL = [
    entry.split(" ", 1)
    for entry in (
        "你好 hello|你 you|我 I|很 very|好 good|吗 question ending|谢谢 thank you|不客气 you're welcome|再见 goodbye|"
        "叫 be called|什么 what|名字 name|是 am, is or are|不 not|对 right or correct|他 he|她 she|呢 and what about|"
        "也 also|高兴 happy|认识 meet or know|老师 teacher|学生 student|忙 busy|累 tired|"
        "中国人 Chinese person|美国人 American person|哪里 where|人 person|都 all or both|我们 we or us|你们 you all|"
        "喝 drink|吃 eat|茶 tea|水 water|咖啡 coffee|要 want|吧 suggestion ending|请 please|喜欢 like|还是 or in a question|米饭 rice|面 noodles|"
        "这 this|那 that|谁 who|有 have|没有 don't have|朋友 friend|妈妈 mom|爸爸 dad|家 home|的 belonging to|"
        "一 one|两 two of something|三 three|四 four|五 five|几 how many|个 counting word|"
        "六 six|七 seven|八 eight|九 nine|十 ten|今天 today|明天 tomorrow|现在 now|点 o'clock|"
        "去 go|来 come|在 be at|学校 school|商店 shop|工作 work|学习 study|中文 Chinese language|"
        "说 speak|会 can or know how to|一点 a little|对不起 sorry|没关系 no problem|"
        "多少 how much|钱 money|块 yuan|买 buy|想 would like to|杯 cup of|大 big|小 small|太 too|"
        "了 change or completion|贵 expensive|苹果 apple|牛奶 milk|好吃 tasty|和 and|热 hot|冷 cold|"
        "看 look or watch|书 book|电影 movie|电话 phone|时候 time or moment|怎么 how|车 car|坐 sit or ride|"
        "昨天 yesterday|早上 morning|晚上 evening|睡觉 sleep|起床 get up|天气 weather|怎么样 how is it|下雨 rain|"
        "漂亮 pretty|新 new|能 be able to|给 give|帮 help|医生 doctor|医院 hospital|饭店 restaurant|"
        "狗 dog|猫 cat|孩子 child|儿子 son|女儿 daughter|岁 years old|年 year|月 month|"
        "听 listen|音乐 music|写 write|字 character|读 read|爱 love|住 live|北京 Beijing|"
        "前面 in front|后面 behind|里 inside|桌子 table|衣服 clothes|水果 fruit|菜 dish|多 many|少 few"
    ).split("|")
]
GLOSS = dict(POOL)
OPEN = 26  # how many of the next unused words a lesson may choose from

# Without one of these nobody can ask anything, and every talk needs a question.
ASKING = ("吗", "什么", "呢", "哪里", "谁", "几", "多少", "怎么", "怎么样", "还是")

# People in the talks. Without a name nobody can answer 你叫什么名字. Names are never taught as
# words, so only these are open: their reading is certain and no part of them is a course word.
NAMES = {"李明": "Li Ming", "王芳": "Wang Fang", "安娜": "Anna", "汤姆": "Tom"}

# A true statement per grammar word. The writer explains it and never invents a rule.
FACTS = (
    ("吗", "吗 at the end turns a statement into a yes or no question"),
    ("很", "很 links a person or thing to an adjective, where English uses is"),
    ("什么", "什么 stays in the place where the answer goes"),
    ("叫", "叫 goes between the person and the name"),
    ("不", "不 goes right before the verb or adjective to make it negative"),
    ("是", "是 links two nouns, it is not used before an adjective"),
    ("呢", "呢 after a person asks the same question back"),
    ("也", "也 goes after the person and before the verb"),
    ("哪里", "哪里 stays in the place where the location goes"),
    ("都", "都 goes after the people it counts and before the verb"),
    ("要", "要 before a thing means want"),
    ("吧", "吧 at the end turns a sentence into a friendly suggestion"),
    ("喜欢", "喜欢 can go before a thing or before another verb"),
    ("还是", "还是 goes between two choices in a question"),
    ("谁", "谁 stays in the place where the person goes"),
    ("没有", "没有 before a thing says that someone does not have it"),
    ("的", "的 goes between the owner and the thing owned"),
    ("个", "个 is the most common counting word between a number and a noun"),
    ("今天", "今天 and other time words go before the verb, never at the end"),
    ("在", "在 goes before a place to say where someone is"),
    ("会", "会 goes before a verb for a skill someone has learned"),
    ("多少", "多少 asks for a number and stays where the number goes"),
    ("想", "想 before a verb means would like to"),
    ("太", "太 before an adjective means too or so"),
    ("怎么", "怎么 goes before the verb to ask how something is done"),
    ("能", "能 goes before a verb to say something is possible"),
    ("给", "给 is followed by the person and then the thing"),
)
# A title promises a skill, the way people search for a lesson.
TITLE = re.compile(r"(?:How to [A-Za-z]|[A-Z][a-z]+ing [A-Za-z])")
HALF_TITLE = re.compile(r"(?i)^(?:how to )?(?:greet|introduce|meet|say|tell|ask|order|buy|find|give|use|call|describe)(?:ing)?$")
TITLE_RULE = "start with How to, or with a word ending in ing"

# Two strangers: hello, names, how they are, who they are. Drinks and prices are for people who can say hello.
PERSON = "(?:[我你您他她们]|" + "|".join(NAMES) + ")"
MEETING = re.compile(
    f"[你您]好|再见|明天见|叫|名字|认识|谁|{PERSON}不?是|{PERSON}呢|是{PERSON}|(?:^|{PERSON})[也都很不]+(?:好|忙|累|高兴)|{PERSON}(?:好|忙|累|高兴)"
)
MEETING_TITLE = re.compile(r"(?i)\b(?:hello|hi|greet\w*|goodbye|meet\w*|names?|introduc\w*|yourself|friends?|people|someone|somebody|strangers?|how .* (?:are|is)|talk\w*|chat\w*|know)\b")
NO_HELLO = "nobody says 你好 in either talk, begin this one with it"
FIRST_TOPIC = "this is the first lesson, people say 你好 and get to know each other, nothing else yet"

# The owner's decision: names first, then how they are, as the map has it. The writer still makes up the lines.
TOLD = re.compile("(?:叫|是)(?:" + "|".join(NAMES) + ")")
STATE = re.compile("(好|忙|累|高兴|开心|舒服|饿|渴)(?:吗|不\\1)|怎么样")


def recalls(p):
    """A lesson of repetition: no new words. The goal leads the talk, and the words of the lesson are those the talk uses."""
    return p.get("kind") in ("practice", "assessment")


def newcomer(p, known):
    """Nobody has taught this learner a word."""
    return "starter" in p and not known


def off_topic(p, known, *talks):
    """Why these talks are no first lesson, or None. Lines that are still missing are not judged."""
    if not newcomer(p, known):
        return None
    for talk in talks:
        # 你好 before 我要牛奶 makes no greeting of it.
        said = [re.sub("^你好(?!吗)", "", z) for z in talk if z]
        if 2 * sum(not z or z in NAMES or bool(MEETING.search(z)) for z in said) < len(said):
            return FIRST_TOPIC
    lines = [z for talk in talks for z in talk]
    return NO_HELLO if all(lines) and len(lines) == 8 and not any("你好" in z for z in lines) else None


def off_goal(p, known, part, lines):
    """What this talk of the first lesson is for, when it is about something else. A talk with a gap is judged later."""
    if not newcomer(p, known) or not lines or not all(lines) or any((TOLD, STATE)[part].search(z) for z in lines):
        return None
    return p["goals"][part]


def aims(p, s):
    """What the two talks are for: as the map says, or after its end as the writer said."""
    goals = p.get("goals") or s.get("goals")
    if rule := p.get("rule"):
        # 先 and 再 hardly fit "say that you are in a meeting", so the goal of an earlier lesson is only an example.
        return [f"use {rule['pattern']} where people really need it, for example when they {goal}" for goal in goals]
    return goals


def rule_note(p):
    """A grammar lesson teaches a rule of the map. Its words may be used, though nobody taught them yet."""
    if not (rule := p.get("rule")):
        return ""
    words = course_map.pieces(rule)
    return "At least one turn must show the rule" + (f", its words {' '.join(words)} are free. " if words else ". ")


def goal_words(part, have):
    """Words without which this talk of the first lesson cannot reach its goal."""
    if part == 0:
        return [] if {"叫", "是"} & {*have} else ["叫"]
    return [] if "怎么样" in have else [z for z in ("好", "吗") if z not in have]


def swapped(first, second):
    """Free models like to ask how somebody is before the names."""
    has = lambda rule, lines: any(rule.search(z) for z in lines if z)  # noqa: E731
    return has(STATE, first) and has(TOLD, second) and not has(TOLD, first) and not has(STATE, second)


def untitled(p, scene, known):
    """Why this is no title for the lesson, or None."""
    if not TITLE.match(scene):
        return TITLE_RULE
    if HALF_TITLE.search(scene):
        return "the title breaks off, say whom or what"
    if newcomer(p, known) and not MEETING_TITLE.search(scene):
        return FIRST_TOPIC
    return None


def words_open(known, count=OPEN):
    """The next words of the start list, or nothing once the factory is on its own."""
    free = [z for z, _ in POOL if z not in known][:count]
    return free if len(free) >= 12 else []


ROOM = 800  # tokens for the answer to a request that is no draft, 400 of them for thinking
SHOWN = 1150  # bytes of known words in a request. More would cut the room for the answer.


UNTAUGHT = "UNKNOWN_WORDS {} was never taught, say it in easier words"


def recall(known, new=(), shown=SHOWN, first=()):
    """The known words for the writer as one line: those that suit this lesson, then the start list, then the latest that fit."""
    first = list(dict.fromkeys(first))
    left = [z for z in known if z not in new and z not in first]
    room = shown + 1

    def fit(words):
        nonlocal room
        out = []
        for z in words:
            room -= len(z.encode()) + 1
            if room < 0:
                break
            out.append(z)
        return out

    latest = [z for z in left if z not in GLOSS]
    return " ".join([*fit(first), *fit(z for z in GLOSS if z in left), *fit(latest[::-1])[::-1]])


SMALL = re.compile("[a-z]{3,}")
PLAIN = {*"the that this what who whom where when how and for one two are his her not with from about other someone something each does do say ask tell find out give use names you your they them their there have has had will would can was were did been word words".split()}
NEAR = 24  # more would push out 我 and 吗


def meant(text):
    """The words of a goal or of a translation that say what it is about."""
    return {w.rstrip("s") for w in SMALL.findall(text.lower())} - PLAIN


def near(p, history):
    """Known words for the goals of this lesson. Late in the course a request cannot show every word, and 商店 was missing in a talk about the shop."""
    goals = p.get("goals") or ()
    about = meant(" ".join(goals))
    same, told = [], []
    for x in history:
        rows = x["record"].get("introduced", ())
        if {*goals} & {*x["record"].get("course", {}).get("goals", ())}:
            same += [r[0] for r in rows]
        told += [r[0] for r in rows if about & meant(r[-1])]
    return [*dict.fromkeys([*course_map.pieces(p.get("rule")), *same, *told])][:NEAR]


def recite(text, known, new=(), first=()):
    """Fill the empty "known" of a request with as many words as the answer leaves room for."""
    from .model_routing import INPUT

    room = max(0, min(SHOWN, INPUT - ROOM - len(text.encode())))
    return text.replace('"known":""', '"known":"' + recall(known, new, room, first) + '"', 1)


def lineage(history):
    """Courses that began before this plan keep their original rules."""
    return all(x["record"].get("course", {}).get("closed") for x in history)


def extend(p, history):
    """Add the beginner limits to a course that started with them."""
    if not lineage(history):
        return p
    known = {z for x in history for z, *_ in x["record"]["introduced"]}
    size = len(known)
    known |= {z for x in history for z in course_map.pieces(x["record"]["course"].get("rule"))}
    p["closed"] = True
    p["turn_max"] = 6 if size < 20 else 7 if size < 40 else p["limit"]
    # The map says what a lesson is about. Without it the list lets the topics grow, a few words at a time.
    free = words_open(known, len(POOL) if "goals" in p else OPEN)
    if p["kind"] == "learn":
        number = 1 + sum(x["record"]["course"]["kind"] == "learn" for x in history)
        taught = [text for z, text in FACTS if z in known]
        p["starter"] = {
            "number": number,
            # Used when a lesson brings no new grammar word: an old rule with new words.
            "again": taught[number % len(taught)] if taught else None,
            "open": free,
            "grammar": [z for z, _ in FACTS if z in free],
            "done": [x["record"].get("topic", "") for x in history][-12:],
        }
        # A few short function words are needed before anything can be said.
        p["preferred"] = 7
    return p


def fact(p, words, known=(), taught=(), refused=()):
    """A prepared true rule, taught word for word: a new grammar word first. None when all were refused."""
    chosen = {z for z, _ in words}
    old = [t for z, t in FACTS if z in known and z not in chosen]
    turn = p["starter"]["number"] % len(old) if old else 0
    ready = [t for z, t in FACTS if z in chosen] + old[turn:] + old[:turn]
    fresh = [t for t in ready if t not in refused]
    return next((t for t in fresh if t not in taught), (fresh or [None])[0])


def fresh_grammar(plan, refused):
    """Grammar words whose prepared rule was not refused in this lesson."""
    return [z for z in plan["grammar"] if not any(t in refused for w, t in FACTS if w == z)]


def uses(word, sentence, known):
    """True when the sentence has this word itself, not only its character: 不 is not in 对不起."""
    table = {z for z in (*known, *GLOSS, *NAMES) if len(z) > len(word) and word in z}
    if word in sentence:
        for z in sorted(table, key=len, reverse=True):
            sentence = sentence.replace(z, "|")
    return word in sentence


def questions(words):
    """How many questions the first words can ask: 你好吗 and 他好吗 are two."""
    w = set(words)
    who = [z for z in ("你", "他", "她") if z in w]
    count = len({"很", "不"} & w and [z for z in ("好", "忙", "累", "高兴") if z in w]) if "吗" in w else 0
    count += "吗" in w and "是" in w
    count += "吗" in w and "认识" in w
    if {"叫", "什么"} <= w:
        count += 1 + ("名字" in w)  # 你叫什么, 你叫什么名字
    return count * len(who) + ({"你", "呢"} <= w)


def starved(plan, chosen, known):
    """Why these words cannot carry two different talks, or None."""
    have = {*chosen, *known}
    lost = [z for z in ("你", "我") if z in plan["open"] and z not in have]
    if lost:
        return "two people talk to each other, include " + ",".join(lost)
    if plan["open"] and not known and (lost := goal_words(0, have) + goal_words(1, have)):
        return "in one talk people tell their names, in the other they ask 你好吗, include " + ",".join(lost)
    # Later lessons can always use the questions of the earlier ones.
    if plan["open"] and not known and questions(chosen) < 2:
        return "only one question can be asked with these words, two different talks need two"
    return None


def complete(plan, rows, known):
    """Add the one basic word that is missing. Without 你 nobody can ask 你叫什么名字."""
    chosen = [r[0] for r in rows if isinstance(r, list) and r]
    if len(chosen) == len(rows) < MOST and starved(plan, chosen, known):
        for z in ("你", "我", *plan["open"]):
            if z in plan["open"] and z not in chosen and not starved(plan, [*chosen, z], known):
                return [*rows, [z, GLOSS[z]]]
    return rows


# The syllabus decides, not the taste of a model.
TOO_HARD = "too hard here: {}, say it with easier everyday words, HSK level {} or below"


def kept(spoken, rows):
    return {f"words[{i}]": "keep the word " + z for i, (z, r) in enumerate(zip(spoken, rows, strict=False)) if r and r[0] != z}


def topic_defects(p, scene, rows, refused=(), known=(), spoken=None):
    """Check the invented topic and its words against the level, not against taste.

    spoken: words taken from finished talks. They stay as they are, only their gloss may change."""
    plan, errors = p["starter"], {}
    if isinstance(scene, str) and (why := untitled(p, scene, known)):
        errors["scene"] = why
    chosen = [r[0] for r in rows if r]
    if spoken:
        return errors | kept(spoken, rows)
    hard = hsk.too_hard(chosen, p["hsk"], GLOSS) if "hsk" in p else ()
    from .draft import COUNTED, phrases

    several = phrases(chosen, known, COUNTED) if "hsk" in p else ()
    for i, row in enumerate(rows):
        # On the map the syllabus knows more easy words than the list to begin with: 哥哥, 星期.
        if plan["open"] and "hsk" not in p and row and row[0] not in plan["open"]:
            errors[f"words[{i}]"] = row[0] + " is not in open"
        elif row and row[0] in NAMES:
            errors[f"words[{i}]"] = "a name is not a word to teach"
        elif row and row[0] in several:
            errors[f"words[{i}]"] = row[0] + " is a phrase, give one word"
        elif row and row[0] in hard:
            errors[f"words[{i}]"] = TOO_HARD.format(row[0], p["hsk"])
    grammar = fresh_grammar(plan, refused)
    if grammar and not set(grammar) & set(chosen) and ("hsk" not in p or fact(p, [r for r in rows if r], known, (), refused) is None):
        errors["words"] = "include one of " + ",".join(grammar[:8])
    elif all(rows) and not set(ASKING) & {*chosen, *known}:
        errors["words"] = "nobody can ask a question, include one of " + ",".join(
            [z for z in ASKING if z in plan["open"]] or ASKING
        )
    elif all(rows) and starved(plan, chosen, known):
        errors["words"] = starved(plan, chosen, known)
    return errors


def unknown(sentence, known):
    """Return the shortest leftover that cannot be read with the known words and the names."""
    # best[i] is (count of unknown characters, their positions) for the first i characters.
    best = [(0, ())]
    for end in range(1, len(sentence) + 1):
        options = [(best[end - 1][0] + 1, best[end - 1][1] + (end - 1,))]
        for start in range(max(0, end - 4), end):
            if sentence[start:end] in known or sentence[start:end] in NAMES:
                options.append(best[start])
        best.append(min(options))
    return "".join(sentence[i] for i in best[-1][1])


def length(sentence):
    """What the learner has to remember of a turn. A name at its end is no burden: 很高兴认识你，安娜."""
    return len(re.sub("|".join(NAMES), "", sentence))


def defect(sentence, p, known):
    if not p.get("closed"):
        return None
    extra = unknown(sentence, known)
    if long := too_long(sentence, p["turn_max"]):
        return long + (f"; {extra} was never taught" if extra else "")
    if extra:
        return UNTAUGHT.format(extra)
    return None


def too_long(sentence, most):
    n = length(sentence)
    return f"TOO_LONG at most {most} Hanzi, this has {n}, names not counted" if n > most else None


def misnamed(sentence, english):
    """A name must be the same person in both languages."""
    for z, name in NAMES.items():
        if (z in sentence) != bool(re.search(rf"(?i)\b{name}\b", english)):
            return f"NAME {z} is {name}, use the same person in both languages"
    return None


def groups(new, sentences):
    """Pair every new word with the first full sentence that uses it, 不 not with 不客气 if possible."""
    words = [w.hanzi for w in new]
    own = {z: [s for s in sentences if uses(z, s.hanzi, words)] or sentences for z in words}
    taught, out = [], []
    for sentence in sentences:
        fresh = [
            w for w in new if w not in taught and w.hanzi in sentence.hanzi and sentence in own[w.hanzi]
        ]
        # The order inside the sentence is the order a learner hears.
        fresh.sort(key=lambda w: (sentence.hanzi.index(w.hanzi), len(w.hanzi)))
        if fresh:
            taught += fresh
            out.append((fresh, sentence))
    if len(taught) != len(new):
        raise ValueError("unused word")
    return out
