"""Evidence-based progression. No prospective lesson text, vocabulary or examples."""

from collections import Counter
from hashlib import sha256
import re
from . import starter
from .tones import tone

# Internal units of coverage, not official exam cutoffs or learner scores.
WEEKS = (10, 14, 20, 28, 40, 52, 64, 76, 90)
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
    return dict(
        step=step,
        level=level,
        week=week + 1,
        kind=kind,
        skill=SKILLS[day],
        domain=domain,
        lens=lens,
        form=FORMS[(week * 5 + min(day, 4)) % min(9, level + 3)],
        goal=f"{'extension' if continuing else 'stage'}-{level}/{week + 1}/{SKILLS[day]}",
        requires=step - 1 if step else None,
        limit=MAXLEN[level - 1],
        continuing=continuing,
    )


def progression(history):
    step = 0
    known = set()
    weekly = set()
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
        if step % 7 == 0:
            weekly.clear()
        if not p.get("grammar"):
            raise ValueError("curriculum coverage")
        if t["kind"] == "learn":
            if (
                focus
                or not len(set(fresh)) == len(fresh) in starter.WORDS
                or known.intersection(fresh)
            ):
                raise ValueError("curriculum coverage")
            weekly.update(fresh)
            known.update(fresh)
        elif (
            fresh
            or not 6 <= len(focus) <= 8
            or not focus <= weekly.intersection(rec["active"])
        ):
            raise ValueError("weekly coverage")
        step += 1
    return target(step)


def due(row):
    active = row["active"]
    return (active[-1] if active else row["first"]) + INTERVALS[min(len(active), 7)]


def select_due(n, mem, count=7, exclude=()):
    # Use real release intervals. Reserve one mature and one recent opportunity.
    pool = [r for z, r in mem.items() if z not in exclude]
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
    week = [x["record"] for x in history[-(p["step"] % 7) :]] if p["step"] % 7 else []
    focus = ()
    if p["kind"] != "learn":
        # Draw across this week's verified lessons without inventing replacements.
        available = {z: mem[z] for r in week for z, _, _ in r["introduced"]}
        prior = set(week[-1]["course"]["focus"]) if p["kind"] == "assessment" else set()
        # One target per skill, then fill by urgency. Keep the test distinct from practice.
        core = tuple(
            select_due(n, {z: mem[z] for z, _, _ in r["introduced"]}, 1, prior)[0]
            for r in week[:5]
        )
        focus = core + select_due(n, available, 3, prior | {x.hanzi for x in core})
        if len(focus) < 6:
            raise ValueError("review capacity")
        rules = [r["course"]["grammar"] for r in week if r["course"]["kind"] == "learn"]
        p["anchor"] = rules[0 if p["kind"] == "practice" else -1]
    recent = [x["record"].get("course", {}) for x in history[-14:]]
    tones = Counter()
    for r in recent:
        tones.update(r.get("tones", {}))
    if tones:
        p["tone_focus"] = min(range(1, 5), key=lambda k: tones[str(k)])
    if p["kind"] == "learn":
        backlog = sum(not r["active"] for r in mem.values())
        p["preferred"] = (
            6 if backlog > 14 or p["level"] == 1 else 7 if p["level"] <= 3 else 8
        )
    p["meanings"] = {x.hanzi: x.gloss for x in focus}
    p["focus"] = [x.hanzi for x in focus]
    starter.extend(p, history)
    return p, select_due(n, mem, 7, set(p["focus"]))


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
    sounds = Counter(str(tone(s)) for x in u.words for s in x.pinyin.split())
    return dict(
        p,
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
        },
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
    return (
        f"Stage {p['level']}: {LEVELS[p['level'] - 1]}. {p['kind']} {skill}, "
        f"{p['domain']}, {p['lens']}. Grammar focus: {rule}. {task} "
        f"Choose a distinct concrete task. Avoid paraphrasing prior goals: {context}. "
    )
