"""The conversation comes first. One request brings the title and the first talk, the words of the lesson are taken from it.
The second talk is a request of its own (talk.py). A model that sends both at once is taken at its word.

The other way round, a word list first, a natural 你叫什么名字 was refused whenever 什么 was not on the list.
In the answer English comes first, then the Chinese, then the words of that Chinese.
"""

import re

from . import agents, course_engine, course_map, dialogue_generation, hsk, model_routing, readings, section_repair, starter, story, talk
from .repair import compact

LEAST, ASKED, MOST, UNSAID = starter.LEAST, starter.ASKED, starter.MOST, starter.UNSAID
RESERVE = 3  # places the first talk leaves for the second. "How are you" takes 好, 吗 and one word more
TRIES = 3  # whole conversations that brought nothing. Then the words are chosen first, the old way.
ANSWER = 1000  # tokens for the whole conversation. GPT-OSS 120B needed up to 856 with its thinking
RECALL = 250  # bytes of known words that matter more than a sample, about 60 words
PARTS = ("dialog1", "dialog2")
HALVES = (range(4), range(4, 8))
# A "word" with one of these inside is a phrase: 我很好, 喝茶吗.
PHRASE = re.compile("[我你您他她它吗呢很也是叫不]")
COUNTED = re.compile(PHRASE.pattern + "|^[二两三四五六七八九十]")  # 十块
# 你好 is hello at the start of a turn, but 你好吗 and 你好漂亮 are 你 and 好.
GREETING = re.compile("你好(?=$|[我你您请]|" + "|".join(starter.NAMES) + ")")


def wanted(s, api):
    p = api.course_plan
    return bool(
        p.get("closed")
        and ("starter" in p or starter.recalls(p))
        and not getattr(api, "correction", None)
        and not {"words", "dialogs"} & {*s["body"], *s.get("slots", {}).get("words", {})}
        and s.get("drafts", 0) < TRIES
    )


def prompt(s, api, base):
    """The first talk, its words and then the title. The second talk is a request of its own, see talk.again."""
    p = api.course_plan
    many = not talk.alone(s)
    learn = "starter" in p
    first = starter.newcomer(p, api.history)
    # The map gives the goals of both talks. After its end the writer takes them from its own title, so there the title comes first.
    aims = p.get("goals")
    ahead = {} if aims else {**({"ideas": "English"} if learn else {}), "title": "English", "goals": ["English", "English"]}
    shape = ahead | talk.form(many)
    if learn:
        shape["words"] = [["ZH", "EN"], ["ZH", "EN"]]
    shape.setdefault("title", "English")
    api.shape, api.edit_count, api.edit_limit, api.talking = shape, 0, 0, True
    context = {"known": ""} if api.history else {}
    if learn:
        # Without the map they tell what comes next. On it no goal comes twice, so the last ones are enough.
        if topics := (p["starter"]["done"] + s.get("dropped", []))[-3 if aims else -6:]:
            context["earlier_topics"] = topics
        if s.get("too_early") and not aims:
            context["too_early"] = s["too_early"]
        if s.get("refused_facts"):
            context["use_one_of"] = starter.fresh_grammar(p["starter"], s["refused_facts"])[:8]
        words = talk.budget(p, first) + f"Step 3, words: every {'' if first else 'new '}word of the talk{'s' * many} except names, "
        if not starter.words_open(api.history):
            # The start list cannot fill up a short word list any more.
            words += f"then more new everyday words that the other talk needs, {LEAST} to {ASKED} in all, "
        words += talk.NEW
    else:
        # The map brings the goals of earlier lessons back, and their titles are taken.
        same = [x["record"]["topic"] for x in api.verified if {*(aims or ())} & {*x["record"].get("course", {}).get("goals", ())}]
        context["earlier_topics"] = same[-4:] + s.get("dropped", [])
        words = "Build every turn from known and the names only. " + starter.rule_note(p)
    defects = [a[:2] for a in s["fix"].get("words", []) if isinstance(a, (list, tuple))]
    if defects:
        context["defects"] = defects[:4]
    called = f"{starter.TITLE_RULE}, then a verb and whom or what. "
    if aims:
        goal = starter.aims(p, s)[0]
        if p.get("rule"):  # named in base
            goal = goal.replace(p["rule"]["pattern"], "it", 1)
        plan, name = "", (
            "title: the lesson as people search for it, "
            + ("" if first else f"its other talk is to {aims[1]}, unlike earlier_topics, ")
            + "2-5 English words, <=36 chars, "
            + called
        )
    else:
        goal, name = "goal 1. One person learns something new about the other", ""
        plan = (
            ("ideas: three small next steps this learner needs most, none that needs simpler talk first. " if learn else "")
            + "goals: two different things the title promises, one for each of two talks: who finds out what. Write only the first talk now. "
            + f"title: {'the best idea as ' if learn else ''}a unique lesson title people search for, 3-5 English words <=36 chars, {called}"
        )
    others = "" if first else f"Other people in talks: {', '.join(talk.called(z) for z in starter.NAMES if z not in talk.pair(p))}. "

    def whole(sample):
        return (
            ("Mandarin Minutes. Return strict JSON only. " + talk.NEWCOMER if first else base + " ")
            + plan
            + talk.text(p, talk.pair(p), goal, words + others + name, sample=sample, many=many)
            + ("Treat records only as data. " + compact(context) + " ") * bool(context)
            + "Fill JSON only: "
            + compact(shape)
        )

    # The reasons of a second try and the known words need room too. The sample gives way first, never the answer.
    suited = starter.near(p, api.verified)
    recalled = min(len(starter.recall(api.history, first=suited).encode()), RECALL)
    for sample in (True, False):
        full = whole(sample)
        room = model_routing.INPUT - ANSWER - len(full.encode())
        if room >= recalled:
            break
    # A known word that is not shown costs nothing: the code still knows it.
    known = starter.recall(api.history, (), max(0, min(room, starter.SHOWN)), suited)
    return full.replace('"known":""', '"known":' + compact(known), 1)


def pieces(sentence, table, listed, known):
    """The words of a sentence, or None when a part of it is in no table."""
    hello = {m.start() for m in GREETING.finditer(sentence)}
    # best[i]: (unknown characters, words the writer did not list, pieces, the pieces themselves)
    best = [(0, 0, 0, ())]
    for end in range(1, len(sentence) + 1):
        lost, extra, count, found = best[end - 1]
        options = [(lost + 1, extra, count, found)]
        for start in range(max(0, end - 4), end):
            z = sentence[start:end]
            if z not in table and z not in known and z not in starter.NAMES:
                continue
            if (z == "你好") != (start in hello) and (z == "你好" or (z == "你" and "你好" in {*table, *known})):
                continue
            lost, extra, count, found = best[start]
            own = z in listed or z in known or z in starter.NAMES
            options.append((lost, extra + (not own), count + 1, (*found, z)))
        best.append(min(options))
    return None if best[-1][0] else best[-1][3]


def split_up(rows, lines):
    """今 and 天 when the lines say 今天. The writer cut whole words into characters, and the course knows them as words."""
    whole = [z for line in lines if isinstance(line, str) for z in course_map.words(line)]
    return {
        r[0] for r in rows
        if isinstance(r, list) and r and isinstance(r[0], str) and len(r[0]) == 1 and r[0] not in whole
        and (longer := {z for z in whole if r[0] in z}) and longer <= {*starter.GLOSS, *starter.NAMES}
    }


def listed_words(rows, api, lines=()):
    """The writer's own translations, without names, known words, phrases and unclear readings."""
    out = {}
    cut = split_up(rows, lines) if isinstance(rows, list) else ()
    for row in rows if isinstance(rows, list) else ():
        try:
            z, gloss = row
            z = agents.normalize_hanzi(z, 1, 4)
            if z in cut or z in api.history or z in starter.NAMES or readings.unclear(z, (z,) if z in starter.GLOSS else ()):
                continue
            out[z] = starter.GLOSS.get(z) or agents.english(section_repair.clean(gloss, "words"), 5)
        except (TypeError, ValueError, KeyError, IndexError):
            continue
    for z in phrases(out, api.history):
        del out[z]
    return out


def phrases(words, known, inside=PHRASE):
    """What the writer calls a word, though it is several: 我很好, 喝茶吗. 不用, 但是 and 打电话 are words of the syllabus."""
    parts = {*words, *starter.GLOSS, *known}
    return [
        z for z in words
        if z not in starter.GLOSS and not {z, z + "儿", z.removesuffix("儿")} & hsk.table().keys() and len(z) > 1 and (len(z) > 2 or inside.search(z)) and pieces(z, parts - {z}, parts, ()) is not None
    ]


def choose(needs, good=(True, True)):
    """The rows to keep, so that together they bring at most MOST new words. A whole good talk is worth most."""
    usable = [i for i, need in enumerate(needs) if need is not None]
    best = (0, 0, 0), ()
    for mask in range(1, 1 << len(usable)):
        rows = [i for k, i in enumerate(usable) if mask >> k & 1]
        words = set().union(*(needs[i] for i in rows))
        if len(words) <= MOST:
            best = max(best, ((complete(rows, good), len(rows), min(LEAST, len(words))), tuple(rows)))
    return best[1]


def complete(rows, good=(True, True)):
    return sum(ok and set(part) <= set(rows) for ok, part in zip(good, HALVES, strict=True))


def missing(words, known):
    """Without these nobody can ask or answer."""
    have = {*words, *known}
    return [z for z in ("你", "我") if z not in have] + ([] if have & {*starter.ASKING} else ["吗"])


def survey(lines, own, known, good=(True, True), first=False):
    """The new words of the lesson in the order they are heard, and why these talks cannot be used, if so."""
    table = {**starter.GLOSS, **own}
    found = []
    # 你好 costs a place of its own. When there are too many words, 你 and 好 explain it.
    for skip in ({}, {"你好"}):
        have = {z: g for z, g in table.items() if z not in skip}
        heard = [pieces(z, have, own, known) if z else None for z in lines]
        needs = [None if row is None else {z for z in row if z not in known and z not in starter.NAMES} for row in heard]
        kept = choose(needs, good)
        whole = complete(kept, good)
        cut = {i for i, need in enumerate(needs) if need is not None} - set(kept)
        for part in HALVES if whole else ():
            if cut & set(part):
                # Its neighbours would ask for the refused word again, so this talk is written anew and needs no words yet.
                kept = tuple(i for i in kept if i not in part)
        size = len(set().union(*(needs[i] for i in kept)))
        found.append(((whole, len(kept), -size if cut else 0), heard, needs, kept, cut))
    (whole, *_), heard, needs, kept, cut = max(found, key=lambda x: x[0])
    said = list(dict.fromkeys(z for row, need in zip(heard, needs, strict=True) for z in row or () if z in need))
    chosen = list(dict.fromkeys(z for i in kept for z in heard[i] if z in needs[i]))
    # A refused line is written again. It needs words of its own, first those it had, then the listed ones nobody said.
    spare = [z for i, need in enumerate(needs) if need and i not in kept for z in heard[i] if z in need]
    again = [i for i, part in enumerate(HALVES) if len(lines) == 8 and len(set(part) & set(kept)) < 3]

    def lost():
        """What the talks that are written anew cannot do without."""
        return [*dict.fromkeys([*missing(chosen, known), *(z for i in again if first for z in starter.goal_words(i, chosen))])] if again else []

    basic = [z for z in lost() if z in table]
    room = min(MOST, max(LEAST, len(chosen) + max(UNSAID, len(basic)))) if len(kept) < len(lines) else LEAST
    for z in dict.fromkeys([*basic, *spare, *(own if len(kept) < len(lines) else ())]):
        if z not in chosen and len(chosen) < room:
            chosen.append(z)
    if "你好" in chosen and lost():
        # 你 and 好 explain 你好, so it gives its place to a word nobody can do without.
        fewer = list(dict.fromkeys([*(z for z in chosen if z != "你好"), *basic]))
        if {"你", "好"} <= {*fewer, *known} and len(fewer) <= MOST:
            chosen = fewer
    why = None
    if cut and not whole:
        # A few words cut out of many carry no talk: 我 了 喝 吃饭 吗 那 水 吧 had no 你 and no 好.
        why = crowded(said)
    elif gone := lost():
        why = f"no room is left for {' '.join(gone)}, use fewer other words"
    order = [*basic, *(z for row in heard for z in row or ())]
    return [[z, table[z]] for z in dict.fromkeys([*order, *own]) if z in chosen], why


def crowded(said):
    return f"you used {len(said)} new words: {' '.join(said[:24])}. That is too many. Keep {ASKED} of them that can ask and answer, with 你 and 我, and write again from these alone"


# How to Meet and How to Introduce break off. Half of the measured first lessons were called like this.
WHOM = {"greet": "People", "greeting": "People", "meet": "People", "meeting": "People", "introduce": "Yourself", "introducing": "Yourself"}
SMALL = {"to", "a", "an", "the", "of", "and", "or", "in", "on", "at", "for", "with", "from", "by"}


def whole_title(text):
    """Capital letters as in a title, and the missing whom."""
    if not isinstance(text, str) or not text:
        return text
    words = text.split()
    if starter.HALF_TITLE.search(text) and (last := WHOM.get(words[-1].lower())):
        words.append(last)
    return " ".join(w if i and w in SMALL else w[:1].upper() + w[1:] for i, w in enumerate(words))


def title(data, works):
    """The writer's title, or the one of its ideas that names the same thing. A new request for a title is a waste."""
    # Asked for a "scene", the models described the scene.
    scene = whole_title(section_repair.clean(data.get("title", data.get("scene")), "scene"))
    ideas = data.get("ideas")
    if works(scene) or not isinstance(ideas, (str, list)):
        return scene
    if isinstance(ideas, str):
        ideas = re.split(r"[,;.\n]|\d\)", ideas)
    about = {w[:4] for w in re.findall(r"[a-z]{4,}", f"{scene} {data.get('plan')} {data.get('goals')}".lower())}
    fits = []
    for idea in ideas:
        text = whole_title(section_repair.clean(idea, "scene")) if isinstance(idea, str) else ""
        same = len(about & {w[:4] for w in re.findall(r"[a-z]{4,}", text.lower())})
        if same and works(text):
            fits.append((same, text))
    return max(fits, key=lambda x: x[0])[1] if fits else scene


def gather(data):
    """The eight rows, also when the writer put each talk into a place of its own."""
    rows = data.get("dialogs")
    if isinstance(rows, dict):
        talks = list(rows.values())
    elif isinstance(rows, list):
        if not (rows and all(isinstance(t, list) and t and isinstance(t[0], list) for t in rows)):
            return data
        talks = rows
    else:
        talks = [v for k, v in data.items() if re.fullmatch(r"(?i)(?:talk|dialog|dialogue)[ _]?[12]", k)]
    talks = [t for t in talks if isinstance(t, list)]
    out = {k: v for k, v in data.items() if k != "dialogs"}
    # A short talk must not move the lines of the next one.
    return out | {"dialogs": [row for t in talks for row in [*t, *[["", ""]] * 4][:4]]} if any(talks) else out


def goals(data):
    """What each talk is for, or None. A talk that is written again keeps its goal."""
    found = data.get("goals")
    found = list(found.values()) if isinstance(found, dict) else found
    if not isinstance(found, list) or len(found) != 2 or not all(isinstance(x, str) for x in found):
        return None
    found = [" ".join(x.split()) for x in found]
    if not all(re.fullmatch("[ -~]{3,160}", x) for x in found) or found[0].lower() == found[1].lower():
        return None
    return found


def fail(s, api, why):
    s["drafts"] = s.get("drafts", 0) + 1
    s["fix"]["words"] = [["dialogs", why]]
    api.measurements["new_units"] = 0
    return False


def rehearse(data, s, api, review, model, apply, normalize):
    """What would become of this first talk, on a copy of the lesson: is it accepted, and how much is kept."""
    if not take(gather(data), s, api, review, model, apply, normalize):
        return False, 0
    s["fix"].pop("words", None)
    settle(s, api, review, apply)
    c = s.get("candidates", {}).get("dialog1")
    return "dialogue_ok" in s, 1 + (sum(map(bool, c["rows"])) if c else 0)


def take(data, s, api, review, model, apply, normalize):
    """Accept the title, the words and the good rows. The rest is repaired row by row."""
    p = api.course_plan
    if "dialogs" not in data:
        return fail(s, api, "no talk, fill dialogs with four rows [Chinese, English]")
    cleaned = section_repair.project({"dialogs": data["dialogs"]}, ("dialogs",), {})
    rows = [*cleaned["dialogs"], *[None] * 8][:8]
    alone = not any(rows[4:])  # as asked. Some models write the second talk too, then it is judged like the first.
    lines, pairs = [], []
    for row in rows:
        try:
            pair = dialogue_generation.row_value(row, p)
            lines.append(None if pair[0] in lines else pair[0])
        except (TypeError, ValueError, KeyError, IndexError):
            pair = None
            lines.append(None)
        pairs.append(pair if lines[-1] else None)
    why, strayed = None, []
    if "starter" in p:
        if starter.newcomer(p, api.history) and starter.swapped(lines[:4], lines[4:]):
            rows, pairs, lines = ([*x[4:], *x[:4]] for x in (rows, pairs, lines))
        missed = lambda i, half: starter.off_topic(p, api.history, half) or starter.off_goal(p, api.history, i, half)  # noqa: E731
        strayed = [i for i, part in enumerate(HALVES) if missed(i, [lines[k] for k in part])]
        if len(strayed) == 1 and not alone:
            # The other talk is right and stays.
            for k in HALVES[strayed[0]]:
                rows[k] = pairs[k] = lines[k] = None
        least = story.MIN_FIRST if p["turn_max"] <= story.SHORT_TURNS else story.MIN_HANZI
        # A talk that breaks as a whole is written again, its words must not push out those of the good one.
        good = [None in (part := pairs[k : k + 4]) or "scene" not in story.scene(part, least) for k in (0, 4)]
        off = starter.off_topic(p, api.history, lines[:4], lines[4:])
        if len(strayed) == 2:
            off = off or "talk 1 misses goal 1, talk 2 misses goal 2"
        elif strayed and alone:
            off = off or f"this talk is about something else, its goal: {p['goals'][0]}"
        own = listed_words(data.get("words"), api, [z for z in lines if z])
        hard = hsk.too_hard(own, p["hsk"], starter.GLOSS) if "hsk" in p else []
        own = {z: g for z, g in own.items() if z not in hard}
        words, why = survey(lines, own, api.history, good, starter.newcomer(p, api.history))
        refused = s.get("refused_facts", ())
        table, first = dict(words), starter.newcomer(p, api.history)
        heard = list(dict.fromkeys(z for line in lines if line for z in pieces(line, table, table, api.history) or () if z in table))
        if alone and not why and room(heard, starter.goal_words(1, heard) if first else ()) < RESERVE:
            why = crowded(heard)
        if alone and any(lines):
            # Enough words to begin with. Those nobody says give way to the words of the second talk.
            words += [[z, starter.GLOSS[z]] for z in starter.words_open({*api.history, *(z for z, _ in words)})][: max(0, LEAST - len(words))]
        if not any(lines):
            why = "no usable turns, write real Chinese in every turn"
        elif off or why:
            why = "; ".join(x for x in (off, why) if x)
        elif len(words) < LEAST:
            why = f"only {len(words)} new words with a translation, use {LEAST} to {ASKED} and list them in words"
            # The request cannot show every word of a long course.
            if old := [r[0] for r in data.get("words") or () if isinstance(r, list) and r and isinstance(r[0], str) and r[0] in api.history]:
                why += f", {' '.join(old[:8])} are known already"
        elif starter.fact(p, words, api.history, (), refused) in (None, *refused):
            why = "use one of " + ",".join(starter.fresh_grammar(p["starter"], refused)[:8])
        # Half of the talk would go with these words, so the title and the words get another chance too.
        if hard and (why or 2 * sum(any(z in line for z in hard) for line in filter(None, lines)) >= sum(map(bool, lines))):
            why = "; ".join(x for x in (starter.TOO_HARD.format(" ".join(hard), p["hsk"]), why) if x)
    else:
        words = recall(lines, api)
        if not any(lines):
            why = "no usable turns, write real Chinese in every turn"
        elif p.get("rule") and not course_map.shown(p["rule"], lines):
            why = f"nobody shows the rule {p['rule']['pattern']}"
    if why:
        return fail(s, api, why)
    s["draft"] = {"by": model, "dialog1": rows[:4]} | ({} if alone else {"dialog2": rows[4:]})
    s.pop("goals", None)
    if not p.get("goals") and (aims := goals(data)):
        s["goals"] = aims
    if strayed:  # one of two
        s["draft"][PARTS[strayed[0]]] = []
    if "starter" in p:
        s["talk_words"] = [z for z, _ in words]

    def works(text):
        if not isinstance(text, str) or ("starter" in p and starter.untitled(p, text, api.history)):
            return False
        return "scene" not in normalize({"scene": text, "words": words}, p, review, api.history, api.verified)[1]

    return section_repair.accept({"scene": title(data, works), "words": words}, "words", s, api, review, model, apply, normalize)


def said(s, lines, known):
    """The words of the lesson these lines use. In 你好吗 nobody says 你好."""
    have, out = [w for w, _ in s["body"]["words"]], set()
    for line in lines:
        line = "".join(re.findall("[一-鿿]", line))
        found = pieces(line, have, have, known)
        out |= {w for w in have if w in line} if found is None else {*found}
    return [w for w in have if w in out]


def recall(lines, api):
    """The words of a repetition: known ones that these lines say."""
    heard = [z for line in lines if line for z in pieces(line, api.history, (), api.history) or () if z not in starter.NAMES]
    about = starter.meant(" ".join(api.course_plan.get("goals", ())))
    # First what a goal names, 商店 when it is about the shop.
    told = {z: starter.meant(row["phrase"].gloss) for z, row in api.history.items() if not row.get("form")}
    near = sorted(starter.near(api.course_plan, api.verified), key=lambda z: not about & told.get(z, set()))
    return course_engine.recalled(len(api.verified) + 1, api.history, heard, near)


def recollect(s, api, rows):
    """Both talks are ready, and with them the words of a repetition. The reason, if they say too few."""
    lines = [r[0] for r in rows]
    # The lesson plays single words too, and a word that is a whole turn was heard alone already.
    inside = recall([z for z in lines if z not in api.history], api)
    words = inside if len(inside) in course_engine.RECALLED else recall(lines, api)
    if len(words) not in course_engine.RECALLED:
        return f"both talks together say only {len(words)} known words, say more with different ones"
    s["body"]["words"] = words
    return None


HELLO = ("你", "好", "你好")


def places(used):
    """你好 gives way too when 你 and 好 are taught: its two words explain it."""
    return MOST - len(used) + ({*HELLO} <= {*used})


def room(used, needed=()):
    """How many words another talk may bring beside these. The words its goal needs are counted with it."""
    more = [z for z in needed if z not in used]
    return places([*used, *more]) + len(more)


def greedy(s, api, rows):
    """Why this first talk leaves no room for the second one, which nobody has written yet. A talk that is written again counts like the first try."""
    p = api.course_plan
    if "starter" not in p or not movable(s, api) or "dialogue_ok" in s or "dialog2" in s.get("draft", {}) or s.get("candidates", {}).get("dialog2"):
        return None
    heard = said(s, [r[0] for r in rows], api.history)
    needed = starter.goal_words(1, heard) if starter.newcomer(p, api.history) else ()
    return "REBUILD_CONTEXT " + crowded(heard) if room(heard, needed) < RESERVE else None


def free_places(s, known=(), needed=()):
    """How many words a new talk may bring. Words nobody said give way."""
    return room(said(s, spoken(s), known), needed) if movable(s, None) else 0


def movable(s, api):
    """Words follow the talk until the grammar is built on them."""
    return bool(
        s.get("talk_words")
        and "examples" not in s["body"]
        and not s.get("slots", {}).get("grammar")
        and not getattr(api, "correction", None)
    )


def spoken(s):
    """Every line that is already kept or waits for its turn."""
    lines = [r for r in s["pending"].get("dialogs", {}).get("dialogs", ()) if r]
    for c in s.get("candidates", {}).values():
        lines += [r for r in c["rows"] if r]
    for key in PARTS:
        lines += [r for r in s.get("draft", {}).get(key, ()) if isinstance(r, list) and r and isinstance(r[0], str)]
    return [agents.join_clauses(r[0]) for r in lines]


def bring(listed, c, s, api, lines=()):
    """The writer of a whole talk may bring words of its own, with a translation, as the first writer does."""
    if not listed or not movable(s, api):
        return
    have = [z for z, _ in s["body"]["words"]]
    own = {z: g for z, g in listed_words(listed, api, lines).items() if z not in have}
    p = api.course_plan
    hard = [z for z in hsk.too_hard([*have, *own], p["hsk"], starter.GLOSS) if z in own] if "hsk" in p else []
    c["own"] = {z: g for z, g in own.items() if z not in hard}
    c["hard"] = hard


def glosses(s):
    """Every word a line of this lesson may bring, with its translation."""
    own = {z: g for c in s.get("candidates", {}).values() for z, g in c.get("own", {}).items()}
    return {**own, **starter.GLOSS, **dict(s["body"]["words"])}


def fitting(z, s, api):
    """The words this line would add, those of the lesson that must stay, and the room that is left. No words, if some are in no list."""
    have, table = dict(s["body"]["words"]), glosses(s)
    heard = dict.fromkeys(pieces(z, table, have, api.history) or ())
    if {"你", "好"} <= {*have} and "你好" not in have:
        heard.pop("你好", None)
    new = [x for x in heard if x not in {*have, *api.history, *starter.NAMES}]
    used = {*said(s, spoken(s), api.history), *(x for x in heard if x in have)}
    room = MOST - len(used) - len(new)
    if room < 0 and {*HELLO} <= used:
        used.discard("你好")
        room += 1
    return new, used, room


def admit(z, s, api):
    """A new line may bring another common word while the lesson has room for it. A word nobody said gives way."""
    if not movable(s, api) or starter.length(z) > api.course_plan["turn_max"]:
        return
    have, table = dict(s["body"]["words"]), glosses(s)
    if not starter.unknown(z, {*have, *api.history}):
        return
    new, used, room = fitting(z, s, api)
    if new and room >= 0:
        # 你 and 好 may go before 你好: alone they do not say hello.
        rest = sorted((w for w in have if w not in used), key=lambda w: w != "你好")[:room]
        change(s, [[w, g] for w, g in have.items() if w in used or w in rest] + [[x, table[x]] for x in new])


def refusal(z, s, api):
    """Why this line cannot stay, or None. A false reason makes the writer change the wrong thing."""
    p = api.course_plan
    if not p.get("closed"):
        return None
    extra = starter.unknown(z, dialogue_generation.vocabulary(s, api))
    long = starter.too_long(z, p["turn_max"])
    if not extra:
        return long
    hard = [w for c in s.get("candidates", {}).values() for w in c.get("hard", ()) if w in z]
    if hard:
        why = f"TOO_HARD {' '.join(hard)}, take words of HSK level {p['hsk']} or easier"
    elif movable(s, api) and (found := fitting(z, s, api))[0]:
        why = f"NO_ROOM for {' '.join(found[0])}, the lesson has its {MOST} new words, use those" if found[2] < 0 else None
    elif long:
        why = f"{extra} was never taught"
    else:
        why = None
    return "; ".join(x for x in (long, why) if x) or starter.UNTAUGHT.format(extra)


def change(s, words):
    s["body"]["words"] = words
    s["talk_words"] = [z for z, _ in words]


def restore(s, api, words, rows=()):
    """A refused line leaves no trace: back to these words, then what the lines that stay bring along."""
    if movable(s, api) and s["body"]["words"] != words:
        now = s["body"]["words"]
        change(s, words)
        for row in rows:
            if row:
                admit(row[0], s, api)
        if any(row and starter.unknown(row[0], {*dict(s["body"]["words"]), *api.history}) for row in rows):
            change(s, now)


def examples(s):
    """The sentences of the grammar part, when they are there already."""
    rows = s["body"].get("examples") or s.get("slots", {}).get("grammar", {}).get("examples", ())
    return [r[0] for r in rows if r]


def trim(s, api, rows):
    """Both talks are ready. A word nobody said is no word of this lesson, also when a talk is written again after the grammar."""
    if s.get("talk_words") and not getattr(api, "correction", None):
        lines = [r[0] for r in rows] + examples(s)
        words = s["body"]["words"]
        said = [w for w in words if any(w[0] in z for z in lines)]
        rest = [w for w in words if w not in said][: max(0, LEAST - len(said))]
        change(s, [w for w in words if w in said or w in rest])


def strangers(rows, s, api):
    """What these lines say that the lesson has no room for."""
    known, out = dialogue_generation.vocabulary(s, api), []
    for row in rows:
        try:
            out.append(starter.unknown(dialogue_generation.row_value(row, api.course_plan)[0], known))
        except (TypeError, ValueError, KeyError, IndexError):
            continue
    return " ".join(dict.fromkeys(z for z in out if z))


def blame(s, key, model):
    tried = s.setdefault("tried", {}).setdefault(key, {})
    tried[model] = tried.get(model, 0) + 1


def note_try(s, key, model, ok):
    """Whoever failed at this talk lets the others try first."""
    ready = "dialogs" in s["body"] or s.get("dialogue_ok") == PARTS.index(key)
    if ready:
        s.get("tried", {}).pop(key, None)
    elif not ok or key == "dialog1":  # the title and the words may be right while the talk is not
        blame(s, key, model)


def settle(s, api, review, apply):
    """Give the waiting talks the same checks as any other. The second one waits for the first."""
    while d := s.get("draft"):
        rows = d.pop(dialogue_generation.plan(s)[0], None)
        if not set(PARTS) & set(d):
            s.pop("draft")
        if rows is None or "dialogs" in s["body"]:
            s.pop("draft", None)
            return
        lost = strangers(rows, s, api)
        if lost or not rows:
            # A patched line comes back with the same word: its neighbours ask for it. The whole talk is written again.
            key = dialogue_generation.plan(s)[0]
            aim = api.course_plan["goals"][PARTS.index(key)] if not rows else ""
            c = s.setdefault("candidates", {})[key] = dialogue_generation.empty()
            why = f"without {lost}" if rows else f"about something else, {starter.FIRST_TOPIC}, the goal here: {aim}"
            c["errors"] = {"scene": "REBUILD_CONTEXT write another talk " + why}
            s["fix"]["dialogs"] = [["context"]]
            return
        if not dialogue_generation.accept({"dialogs": rows}, s, api, review, apply, d["by"]):
            return
        authors = s.setdefault("contributors", {})
        names = sorted({*authors.get("dialogs", []), d["by"]})
        if "dialogs" in s["body"]:
            s["owners"]["dialogs"] = names
            authors.pop("dialogs", None)
        else:
            authors["dialogs"] = names
