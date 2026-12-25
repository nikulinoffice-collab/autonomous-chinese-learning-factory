"""Evidence-based progression. No prospective lesson text, vocabulary or examples."""

from collections import Counter
from hashlib import sha256
import re
from . import course_map, hsk, starter
from .tones import tone

# HSK 1 to 6 as the map has them, course_map.txt. Levels 7 to 9 are not on it yet and follow the lists below.
WEEKS = (*course_map.sizes(), 64, 76, 90)
LEVELS = (
    "basic recognition",
    "short exchanges",
    "connected daily speech",
    "independent narration",
    "explanation and comparison",
    "structured argument",
    "register and inference",
    "critical synthesis",
    "nuanced mediation",
)
DOMAINS = (
    "personal life",
    "daily routines",
    "food and shopping",
    "places and travel",
    "study",
    "health",
    "relationships",
    "services",
    "leisure",
    "work",
    "culture",
    "community",
    "technology",
    "environment",
    "public affairs",
    "research",
)
LENSES = (
    "essentials",
    "time and sequence",
    "choice",
    "quantity",
    "planning",
    "change",
    "causes",
    "constraints",
    "perspectives",
    "solutions",
    "consequences",
    "evaluation",
)
SKILLS = (
    "listening",
    "speaking",
    "reading",
    "writing",
    "translation",
    "integration",
    "assessment",
)
FORMS = (
    "word order",
    "questions",
    "negation",
    "time and aspect",
    "modification",
    "comparison",
    "complements",
    "clause linking",
    "discourse structure",
)
INTERVALS = (1, 3, 7, 14, 30, 60, 90, 180)
RECALLED = range(6, 9)  # words of a lesson that repeats, the database counts them too
SENTENCES = ("recall", "questions", "new")  # they stay with the approved lesson, the history needs only the words
BESIDE = 4  # and at most so many of them are new, only in the lessons written ahead
MAXLEN = (8, 9, 10, 11, 12, 13, 14, 15, 16)


def target(step):
    if step < 0:
        raise ValueError("negative progress")
    week, day = divmod(step, 7)
    level = 1
    for size in WEEKS:
        if week < size:
            break
        week -= size
        level += 1
    continuing = level > 9
    level = min(level, 9)
    width = min(16, 6 + level * 2)
    domain = DOMAINS[week % width]
    lens = LENSES[(week // width) % len(LENSES)]
    kind = "learn" if day < 5 else "practice" if day == 5 else "assessment"
    skill, turn = SKILLS[day], ""
    if entry := course_map.lesson(step):
        kind = entry["kind"]
        skill = "grammar" if entry["rule"] else skill
        # A week may have two or three grammar lessons, and the goal of every lesson has its own name.
        turn = f"-{day}" if entry["rule"] else ""
    return dict(
        step=step,
        level=level,
        week=week + 1,
        kind=kind,
        skill=skill,
        domain=domain,
        lens=lens,
        form=FORMS[(week * 5 + min(day, 4)) % min(9, level + 3)],
        goal=f"{'extension' if continuing else 'stage'}-{level}/{week + 1}/{skill}{turn}",
        requires=step - 1 if step else None,
        limit=MAXLEN[level - 1],
        continuing=continuing,
    )


def progression(history):
    step = 0
    known = set()
    for item in history:
        rec = item["record"]
        p = rec.get("course")
        if "course" not in rec and not step:
            known.update(x[0] for x in rec["introduced"])
            continue  # verified pre-migration records count for vocabulary only
        t = target(step)
        if not p or any(p.get(k) != t[k] for k in t) or not p.get("reviewed"):
            raise ValueError("curriculum prerequisite")
        fresh = [x[0] for x in rec["introduced"]]
        focus = set(p["focus"])
        if not p.get("grammar"):
            raise ValueError("curriculum coverage")
        if t["kind"] == "learn":
            if (
                focus
                or not len(set(fresh)) == len(fresh) in starter.WORDS
                or known.intersection(fresh)
            ):
                raise ValueError("curriculum coverage")
            known.update(fresh)
        elif (
            len(focus) not in RECALLED
            or not len({*fresh}) == len(fresh) <= BESIDE
            or known.intersection(fresh)
            or not focus.issuperset(fresh)
            or not focus.difference(fresh) <= known.intersection(rec["active"])
        ):
            raise ValueError("review coverage")
        else:
            known.update(fresh)
        step += 1
    return target(step)


def due(row):
    active = row["active"]
    return (active[-1] if active else row["first"]) + INTERVALS[min(len(active), 7)]


def select_due(n, mem, count=7, exclude=()):
    # Use real release intervals. Reserve one mature and one recent opportunity.
    pool = [r for z, r in mem.items() if z not in exclude and not r.get("form")]
    pool.sort(
        key=lambda r: (
            due(r) > n,
            bool(r["active"]),
            due(r),
            len(r["seen"]),
            r["phrase"].hanzi,
        )
    )
    picks = []
    for predicate in (
        lambda r: r["first"] == n - 1,
        lambda r: r["active"] and due(r) <= n,
    ):
        choice = next((r for r in pool if predicate(r) and r not in picks), None)
        if choice:
            picks.append(choice)
    for r in pool:
        if len(picks) >= count:
            break
        if r not in picks:
            picks.append(r)
    return tuple(r["phrase"] for r in picks[:count])


def prepare(history, mem):
    return select_material(progression(history), history, mem)


def select_material(p, history, mem):
    n = len(history) + 1
    entry = course_map.lesson(p["step"])
    week = [x["record"] for x in history[-(p["step"] % 7) :]] if p["step"] % 7 else []
    if p["kind"] != "learn":
        lessons = [r for r in week if r["course"]["kind"] == "learn"]
        taught = [
            r["course"]["grammar"]
            for r in (week if lessons else [x["record"] for x in history[-56:]])
            if r["course"]["kind"] == "learn" or r["course"].get("rule")
        ]
        p["anchor"] = taught[p["step"] % len(taught) if not lessons else 0 if p["kind"] == "practice" else -1]
    recent = [x["record"].get("course", {}) for x in history[-14:]]
    tones = Counter()
    for r in recent:
        tones.update(r.get("tones", {}))
    if tones:
        p["tone_focus"] = min(range(1, 5), key=lambda k: tones[str(k)])
    if p["kind"] == "learn":
        backlog = sum(not r["active"] for r in mem.values() if not r.get("form"))
        p["preferred"] = (
            6 if backlog > 14 or p["level"] == 1 else 7 if p["level"] <= 3 else 8
        )
    # The words of a repetition are known when its talks are written, see recalled().
    p["meanings"], p["focus"] = {}, []
    if entry:
        # Kept with the released lesson. A later edit of the map does not change what it was made for.
        p["goals"] = entry["goals"]
        if entry["rule"]:
            p["rule"] = entry["rule"]
            p["anchor"] = f"{p['rule']['pattern']}, {p['rule']['fact']}"
        if p["kind"] == "learn":
            p["hsk"] = hsk.ceiling(p["level"], mem)
    starter.extend(p, history)
    return p, select_due(n, mem, 7)


def recalled(n, mem, said, near=()):
    """The words of a repetition: of the known ones its talks say, half for its goals and half that are due first. In the order they are heard."""
    said = [z for z in dict.fromkeys(said) if z in mem and not mem[z].get("form")]
    chosen = [z for z in near if z in said][: RECALLED[-1] // 2]
    chosen += [x.hanzi for x in select_due(n, {z: mem[z] for z in said}, RECALLED[-1] - len(chosen), set(chosen))]
    return [[z, mem[z]["phrase"].gloss] for z in said if z in chosen]


def with_words(p, words):
    """The plan of a repetition, complete with the words its talks brought back."""
    return p if p["focus"] or not starter.recalls(p) else p | {"focus": [z for z, _ in words], "meanings": {z: g for z, g in words}}


def known(mem, p):
    """The words this lesson may use. The rule of a grammar lesson brings its own: 比, 因为 and 所以."""
    return mem | {z: mem.get(z) or {"form": True} for z in course_map.pieces(p.get("rule"))}


def signature(text):
    parts = re.findall("[a-z]+", text.lower())
    return frozenset(
        t.rstrip("s")
        for t in parts
        if t
        not in {
            "a",
            "an",
            "in",
            "the",
            "at",
            "on",
            "of",
            "to",
            "for",
            "and",
            "your",
            "my",
        }
    )


def overlap(a, b):
    return len(a & b) / max(1, len(a | b))


def same_word(a, b):
    """Rules that name different Chinese words are different rules."""
    from .agents import rule_word

    a, b = rule_word(a), rule_word(b)
    return not a or not b or a == b


def fingerprints(u):
    return sorted({sha256(x.hanzi.encode()).hexdigest()[:16] for x in u.sentences})


def check(u, p, history):
    title = signature(u.scene)
    if not title or len(u.scene) > 36 or not 2 <= len(u.scene.split()) <= 5:
        raise ValueError("scene")
    if p["focus"] and set(p["focus"]) != {x.hanzi for x in u.words}:
        raise ValueError("review targets")
    if p["focus"] and any(p["meanings"][x.hanzi] != x.gloss for x in u.words):
        raise ValueError("review targets")
    fp = set(fingerprints(u))
    for item in history:
        r = item["record"]
        old = r.get("course", {})
        if overlap(title, signature(r.get("topic", ""))) >= 0.8:
            raise ValueError("repeated scene")
        if len(fp.intersection(old.get("sentences", ()))) >= 5:
            raise ValueError("repeated dialogue")
        if (
            p["kind"] == "learn"
            and old.get("domain") == p["domain"]
            and old.get("skill") == p["skill"]
            and overlap(signature(u.rule), signature(old["grammar"])) >= 0.85
            and same_word(u.rule, old["grammar"])
        ):
            raise ValueError("repeated grammar")


def evidence(u, p):
    following = target(p["step"] + 1)
    entry = course_map.lesson(p["step"] + 1) or {}
    sounds = Counter(str(tone(s)) for x in u.words for s in x.pinyin.split())
    return dict(
        {k: v for k, v in p.items() if k not in SENTENCES},
        grammar=u.rule,
        upcoming={
            k: following[k]
            for k in (
                "level",
                "week",
                "domain",
                "skill",
                "continuing",
                "kind",
                "form",
                "lens",
            )
        }
        | ({"goals": entry["goals"]} if entry else {})
        | ({"rule": entry["rule"]["pattern"]} if entry.get("rule") else {}),
        tones=dict(sounds),
        sentences=fingerprints(u),
        characters="".join(sorted(set("".join(x.hanzi for x in u.words)))),
        reviewed=True,
    )


def brief(p, history, candidate=None):
    prev = [x["record"] for x in history if x["record"].get("course")]
    prior = [x["topic"] for x in prev if x["course"]["domain"] == p["domain"]][-3:]
    prior += [x["topic"] for x in prev[-2:]]
    if candidate:

        def similarity(x):
            return overlap(
                signature(candidate.scene), signature(x.get("topic", ""))
            ) + 0.4 * overlap(
                signature(candidate.rule),
                signature(x.get("course", {}).get("grammar", "")),
            )

        nearest = sorted((x["record"] for x in history), key=similarity, reverse=True)[
            :2
        ]
        prior = [
            x.get("topic", "") + " " + x.get("course", {}).get("grammar", "")[:45]
            for x in nearest
        ] + prior
    context = " | ".join(dict.fromkeys(prior))[:155]
    skill = p["skill"]
    task = {
        "listening": "Use contrasting sounds in dialogue.",
        "speaking": "Elicit a spontaneous response.",
        "writing": "Require handwritten recall in homework.",
        "reading": "Require character recognition.",
        "translation": "Require translation from memory.",
        "integration": "Combine this week's skills.",
        "assessment": "Test unaided recall with new situations.",
    }.get(skill, "")
    if "tone_focus" in p:
        task += f" Reinforce tone {p['tone_focus']} where natural."
    if prev:
        task += " Build on " + prev[-1]["topic"] + "."
    if "starter" in p:
        # The writer gets the earlier titles as earlier_topics, the other steps do not need them.
        return f"Lesson {p['starter']['number']} of a course that began from zero, {LEVELS[p['level'] - 1]}. "
    rule = p.get("anchor") or p["form"]
    if "goals" in p:
        # The map gives every lesson its goals, so nothing else has to keep the lessons apart.
        return (
            f"Lesson {p['step'] + 1} of a course that began from zero, {LEVELS[p['level'] - 1]}. "
            + ("One rule to teach" if "rule" in p else "The learner uses again what was taught")
            + f", no new words. Grammar focus: {rule}. "
        )
    return (
        f"Stage {p['level']}: {LEVELS[p['level'] - 1]}. {p['kind']} {skill}, "
        f"{p['domain']}, {p['lens']}. Grammar focus: {rule}. {task} "
        f"Choose a distinct concrete task. Avoid paraphrasing prior goals: {context}. "
    )
