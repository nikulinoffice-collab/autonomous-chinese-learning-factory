"""Resumable author edits. Slots never confer approval or replace whole-lesson QA."""

import re
from copy import deepcopy

from . import agents, course_map, grammar_lab, starter, story, variants
from .repair import compact

PREPARED = frozenset(text for _, text in starter.FACTS)
FIELDS = {"words": ("scene", "words"), "grammar": ("grammar", "examples", "homework")}
NUMBERS = [
    "zero",
    "one",
    "two",
    "three",
    "four",
    "five",
    "six",
    "seven",
    "eight",
    "nine",
]


def clean(value, field):
    if not isinstance(value, str):
        return value
    value = " ".join(value.split()).translate(str.maketrans("’–—‐‑，？！。", "'----,?!.", "“”\"()[]「」『』"))
    # yes/no is how teachers write. The voice reads "yes or no", and it stays one word.
    value = re.sub(r"(?i)\byes ?/ ?no\b", "yes-or-no", value)
    value = re.sub(r"(?i)\band/or\b", "or", value)
    value = re.sub(r"(?<=[A-Za-z]) ?/ ?(?=[A-Za-z])", " or ", value)
    value = re.sub(r" ?[:;] ", ", ", value).replace("…", "...")
    # Only unambiguous English counts. Leave dates, IDs, decimals and ordinals alone.
    if field == "homework":
        value = re.sub(
            r"(?<!\S)([0-9])(?= (?:new |short |different |SVO |SOV |simple |compound |Mandarin |Chinese )?(?:sentences|words|questions|examples|phrases|lines|times|responses|replies|dialogues)\b)",
            lambda m: NUMBERS[int(m[1])],
            value,
            flags=re.IGNORECASE,
        )
    return value


GAP = re.compile(r"(?<=[一-鿿，。？！、,?!]) +(?=[一-鿿，。？！、,?!])")
# 二块 and 二个 are never said, 第二个 and 十二块 are.
TWO = re.compile("(?<![十第百千零一二三四五六七八九初周])二(?=[个块杯本张只瓶碗份件]|点(?![零一二三四五六七八九](?!十)))")
GLUED = re.compile(r"([一-鿿][一-鿿，。？！、,?! ]*)[-–—:|]?\s*([A-Za-z].*)")


# What people say at once, but the course teaches the common form of it.
COMMON = (
    (re.compile("^(?:嗨|嘿|哈喽|哈啰)[，！,!]?(?=你好|您好)"), ""),
    (re.compile("^(?:嗨|嘿|哈喽|哈啰)[，！,!]?(?=[一-鿿])"), "你好，"),
    (re.compile("^(?:嗨|嘿|哈喽|哈啰)(?=[。！!]?$)"), "你好"),
    (re.compile("咋样"), "怎么样"),
    (re.compile("(?<![一-鿿])啥|啥(?=名字|$|[。？?])"), "什么"),
    # An adjective alone compares, 高兴认识你 and 我也高兴 need 很.
    (re.compile("(^|(?<![很真太不挺])[，。！]|我也?)高兴(?=认识[你您]|见到?[你您]|[，。！]|$)"), r"\1很高兴"),
)
MET_TOO = re.compile("^(我也很高兴)(?:认识|见到?)[你您]")


def common(line, most):
    """嗨 in one line cost a whole good talk on December 24. most: Hanzi a turn may have."""
    for said, plain in COMMON:
        line = said.sub(plain, line)
    return MET_TOO.sub(r"\1", line) if most and starter.length("".join(re.findall("[一-鿿]", line))) > most else line


def tidy(data, most=None):
    """Slips of typing that never deserve a new request: 我 要 苹果, 二块, a pair written as one text."""
    out = dict(data)
    for key in ("words", "dialogs", "examples", *variants.MORE):
        if not isinstance(data.get(key), list):
            continue
        rows = out[key] = []
        for row in data[key]:
            if isinstance(row, str) and (m := GLUED.fullmatch(row.strip())):
                row = [m[1].strip(), m[2]]
            if isinstance(row, list) and row and isinstance(row[0], str):
                row = [TWO.sub("两", GAP.sub("", row[0].strip())), *row[1:]]
                if key == "dialogs" or key in variants.MORE:
                    row[0] = common(row[0], most)
            rows.append(row)
    if isinstance(data.get("broken"), str):
        out["broken"] = GAP.sub("", data["broken"].strip())
        if data.get("point") not in ("二", "两"):  # else 二个 may be the mistake to find
            out["broken"] = TWO.sub("两", out["broken"])
    return out


def row_fault(why, row, p):
    """The short code of a refused example in words the writer can act on."""
    from .repair import bounds

    z = agents.join_clauses(row[0]).strip("。？！?!. ")[:8] if isinstance(row, list) and row and isinstance(row[0], str) else ""
    return {
        "duplicate": f"{z} is already in the lesson, write a new sentence about another person or thing",
        "pair": "give two texts, the Chinese sentence and its English translation",
        "hanzi characters": story.foreign(row[0] if isinstance(row, list) and row else "?a").split(" ", 1)[1] + " in the Chinese sentence",
        "hanzi length": f"2-{p.get('turn_max') or bounds('examples', p)[1]} Hanzi",
        "English field": f"plain English sentence, at most {story.ENGLISH_WORDS} words, only letters and ,.!?'-",
    }.get(why, why)


LENGTHS = {"scene": (2, 5, 36), "grammar": (4, 14, 81), "homework": (3, 9, 81)}


def fault(field, text):
    """What is really wrong with an English line. A false reason makes the writer change the wrong thing."""
    lo, hi, most = LENGTHS[field]
    said = agents.spoken_rule(text) if field == "grammar" else text
    odd = "".join(dict.fromkeys(re.sub(r"[a-zA-Z ,.?!'’\-]", "", said)))
    count = len(said.split())
    if odd:
        return "write numbers as words" if odd.isdigit() else f"do not use {odd[:8]} here, only English letters and ,.!?'-"
    if not lo <= count <= hi:
        return f"{lo}-{hi} words, got {count}"
    if len(said) > most:
        return f"at most {most} characters, got {len(said)}"
    if field == "scene":
        return "too close to an earlier title, choose another situation"
    return f"one plain English sentence, {lo}-{hi} words"


def sentence(z, english, field):
    if field == "words" or not (isinstance(z, str) and isinstance(english, str)):
        return english
    return story.polish(z, english)


def project(data, keys, metrics):
    if not set(keys).intersection(data):
        raise ValueError("schema")
    out = {}
    for k in keys:
        if k not in data:
            continue
        v = data[k]
        if isinstance(v, list) and k in ("words", "examples", "dialogs"):
            v = [
                [r[0], sentence(r[0], clean(r[1], k), k)]
                if isinstance(r, list) and len(r) == 2
                else r
                for r in v
            ]
        else:
            v = clean(v, k)
        out[k] = v
    metrics["filtered_keys"] = len(data) - len(out)
    metrics["normalized_fields"] = [k for k in out if data[k] != out[k]]
    return out


def settled(api):
    """Every text of the approved lesson that a length edit starts from. New rules do not judge it again."""
    prior = (getattr(api, "correction", None) or {}).get("prior") or {}
    return frozenset(x for v in prior.values() for x in ([v] if isinstance(v, str) else [r[0] for r in v]))


def taught(s):
    """Words that finished talks use. Only their translation may change."""
    return s.get("talk_words") or ([z for z, _ in s["body"]["words"]] if {"words", "dialogs"} <= {*s["body"]} else None)


def layout(role, p, n=0):
    if role == "grammar":
        return "examples", 2
    if starter.recalls(p):
        return "words", n  # its talks bring them, nobody is asked for a list
    return "words", n if n in starter.wanted(p) else max(starter.LEAST, min(starter.ASKED, p.get("preferred") or 6))


def reopen(s, role, actions):
    field, _ = layout(role, {})
    fields = {x[0] for x in actions}
    if role == "words":
        # The checked translation was refused, or it is too long. Now the writer may bring another.
        words = [z for z, _ in s["body"]["words"]]
        named = [words if x[1] is None else [words[x[1]]] for x in actions if x[0] == "words"]
        s["regloss"] = sorted({*s.get("regloss", ()), *(z for rows in named for z in rows)})
    if "grammar" in fields and s["body"].get("grammar") in PREPARED:
        # Teach another prepared rule instead of offering the refused one again.
        s.setdefault("refused_facts", []).append(s["body"]["grammar"])
    part = {k: deepcopy(s["body"][k]) for k in FIELDS[role] if k not in fields}
    if field in fields:
        rows = deepcopy(s["body"][field])
        for k, i, *_ in actions:
            if k == field:
                if i is None:
                    rows = [None] * len(rows)
                    break
                rows[i] = None
        part[field] = rows
    s.setdefault("slots", {})[role] = part
    s.setdefault("contributors", {})[role] = list(s["owners"].get(role, []))


def unfounded(s, role, api):
    """An unfinished lesson may still hold a rule about a word that has none."""
    slot = s.get("slots", {}).get(role, {})
    rule = s.get("rule")
    if role != "grammar" or not rule or not grammar_lab.inventing(s, api) or slot.get("grammar") != rule["text"]:
        return
    if (words := grammar_lab.points(s)) and rule["point"] not in words:
        grammar_lab.drop(s)
        slot.pop("grammar")
        slot["examples"] = [None] * len(slot.get("examples", [None, None]))
        s["fix"][role] = [["grammar", f"{rule['point']} has no rule of its own"]]


def prepared(s, role, api):
    """Once invention has failed, pin a checked rule. The writer only illustrates it."""
    if (
        role != "grammar"
        or "starter" not in api.course_plan
        or getattr(api, "correction", None)
        or grammar_lab.inventing(s, api)
    ):
        return
    slot = s.setdefault("slots", {}).setdefault(role, {})
    text = starter.fact(
        api.course_plan,
        s["body"]["words"],
        set(api.history),
        grammar_lab.earlier(api),
        s.get("refused_facts", ()),
    )
    if text and slot.get("grammar") not in PREPARED:
        slot["grammar"] = text
        point = agents.rule_word(text)
        words = {w for w, _ in s["body"]["words"]} | set(api.history)
        rows = [r if r and starter.uses(point, r[0], words) else None for r in slot.get("examples", [])]
        if rows:
            # Something must stay open, or there is nothing to ask the writer for.
            slot["examples"] = [None, *rows[1:]] if all(rows) else rows


REFUSALS = 6  # of one section, by the reviewer
SPENT = 36  # useful answers for one lesson. A normal lesson needs about ten.
REBUILT = 6  # talks written anew. Every second one is good, so after six the words are to blame.
STALLED = 10  # answers in a row that brought nothing new. In simulated lessons that passed, never more than 7.


SHARED = ", the two sentences share its words, each has at least one and together they have all"


def stuck(s, api):
    """The writer and the reviewer go in circles, in any lesson and in a length edit too."""
    return bool(
        api.course_plan.get("closed")
        and (
            max(s.get("turned", {}).values(), default=0) >= REFUSALS
            or s.get("spent", 0) >= SPENT
            or s.get("stalled", 0) >= STALLED
            or s.get("rebuilt", 0) >= REBUILT
        )
    )


def exhausted(s, role, api):
    """Every prepared rule for these words was refused. Offering one again wastes requests."""
    return bool(
        role == "grammar"
        and s.get("refused_facts")
        and "starter" in api.course_plan
        and not getattr(api, "correction", None)
        and not grammar_lab.inventing(s, api)
        and "grammar" not in s.get("slots", {}).get(role, {})
        and not starter.fact(
            api.course_plan,
            s["body"]["words"],
            set(api.history),
            grammar_lab.earlier(api),
            s["refused_facts"],
        )
    )


def restart(s, day):
    """Begin the lesson again, with other words unless it repeats old ones. Keep what was refused, and the model statistics."""
    s.setdefault("dropped", []).append(s["body"].get("scene", ""))
    s.update(body={}, owners={}, fix={}, pending={}, fails={}, rejections={}, turned={}, spent=0, stalled=0, restarted=day)
    for k in (
        "slots locked contributors candidates row_authors dialogue_ok rule rule_fails refused_points checked "
        "review_step ordered review165 local_qa verdict reviewer route source units rebuilt tried draft drafts talk_words goals fitting regloss ruleless"
    ).split():
        s.pop(k, None)


def request(s, role, api):
    unfounded(s, role, api)
    prepared(s, role, api)
    if role == "words" and starter.recalls(api.course_plan):
        s.setdefault("slots", {}).setdefault(role, {}).setdefault("words", s["body"].get("words", []))
    fixed = s.get("slots", {}).get(role, {})
    field, count = layout(role, api.course_plan, len(fixed.get("words", [])))
    rows = fixed.get(field, [None] * count)
    gaps = [i for i, r in enumerate(rows) if not r]
    need = [k for k in FIELDS[role] if (k == field and gaps) or k not in fixed]
    if not need:
        raise ValueError("no open fields")
    shape = {
        k: ([["ZH", "EN"] for _ in gaps] if k == field else "English") for k in need
    }
    if "starter" in api.course_plan and "goals" not in api.course_plan and {"scene", "words"} <= set(shape):
        # Comparing three ideas first gives a better topic than taking the first one.
        shape = {"ideas": "English", **shape}
    if role == "grammar" and "grammar" in shape and grammar_lab.inventing(s, api):
        shape = {"point": "ZH", **shape, "broken": "ZH"}
    api.shape = shape
    api.edit_count = (
        len(need) - int(field in need) + (len(gaps) if field in need else 0)
    )
    api.edit_limit = 0
    if any(fixed.get(k) for k in FIELDS[role]) and api.edit_count <= 3:
        api.edit_limit = (
            (100 if need in (["words"], ["homework"]) else 150)
            if api.edit_count == 1
            else 150 * api.edit_count
        )
    return shape, fixed


def prompt(s, role, api, base):
    from . import draft

    if role == "words" and draft.wanted(s, api):
        return draft.prompt(s, api, base)
    shape, fixed = request(s, role, api)
    # Asked for a "scene", the models describe the scene.
    api.shape = shape = {"title" if k == "scene" else k: v for k, v in shape.items()}
    p = api.course_plan
    requirements = {
        "grammar": "explain fact_to_teach in one plain English sentence, 4-14 words, no Hanzi",
        "homework": "practice task in this same situation, 3-9 English words, spell numbers out",
        "examples": f"{len(shape.get('examples', []))} sentences using that pattern, contrasting full sentences a person would say, 2-{p.get('turn_max', p['limit'])} simplified Hanzi, with ， only where a speaker pauses, natural US sentence 1-8 words with articles. Never copy a forbidden line",
        "words": f"{len(shape.get('words', []))} everyday spoken words for this situation, nothing technical, new unique pairs, 1-4 simplified Hanzi, US gloss 1-5 words",
        "ideas": "three different things this learner would want to be able to say next, comma separated",
        "scene": "one concrete moment between two people, unique English title 2-5 words <=36 chars",
    }
    aims = p.get("goals")
    if point := next((parts[0] for parts in (p.get("rule") or {}).get("forms", ()) if len(parts[0]) <= 4), None):
        requirements["grammar"] = f"explain fact_to_teach in one plain English sentence, 4-13 words, name {point} in it in Hanzi, no other Hanzi and no pinyin"
    if p.get("rule") and course_map.spread(p["rule"], p.get("turn_max", p["limit"])):
        requirements["examples"] += SHARED
    if aims and role == "words":
        requirements["scene"] += f". The lesson has two talks, 1: {aims[0]}, 2: {aims[1]}"
    if "starter" in p and role == "words":
        requirements["scene"] = (
            ("a" if aims else "the best idea as a") + " lesson title people would search for, naming what the learner will be able to say, "
            f"2-5 words <=36 chars, {starter.TITLE_RULE}. "
            + (f"The lesson has two talks, 1: {aims[0]}, 2: {aims[1]}. " if aims else "")
            + "The two people must be able to have this talk with vocab, known words and names like 李明 only"
        )
        requirements["words"] = (
            f"{len(shape.get('words', []))} words "
            + (f"that this talk needs, from open or other everyday ones of HSK level {p['hsk']} or easier" if "hsk" in p else "copied from open that this talk needs")
            + ", enough for two different questions and their answers, with US gloss"
            + (", none from known" if "hsk" in p else ". At least one from grammar")
            + ("" if set(starter.ASKING) & set(api.history) else ", and one that asks, like 吗")
            if p["starter"]["open"]
            else f"{len(shape.get('words', []))} new everyday words this talk needs, the most common ones people say"
            + (f" of HSK level {p['hsk']} or easier, " if "hsk" in p else ", ")
            + "only one step harder than known, 1-4 simplified Hanzi, US gloss 1-5 words, none from known"
        )
        if starter.newcomer(p, api.history):
            requirements["scene"] += ". Topic: " + starter.FIRST_TOPIC
        if taught(s):
            requirements["scene"] = f"a lesson title people would search for that fits talk, 2-5 words <=36 chars, {starter.TITLE_RULE}"
    if role == "words" and taught(s):
        requirements["words"] = "the words of replace, unchanged and in this order, each with a better US gloss 1-5 words than the one shown"
    context = {"fixed": fixed}
    if role == "grammar":
        b = s["body"]
        if p.get("closed"):
            context["known"] = ""
            context["names"] = list(starter.NAMES)
            context["rule"] = (
                f"Examples use only vocab, known words and names, at most {p['turn_max']} Hanzi"
            )
        if "starter" in p:
            if getattr(api, "correction", None):
                context["fact_to_teach"] = b.get("grammar", "")
            elif grammar_lab.inventing(s, api):
                if "grammar" in shape:
                    words = grammar_lab.points(s)
                    requirements.update(grammar_lab.requirements(words))
                    context["earlier_rules"] = grammar_lab.earlier(api)[-10:]
                    if words:
                        context["new_grammar_words"] = words
                    if refused := s.get("refused_points"):
                        context["refused_words"] = refused
                else:
                    context["fact_to_teach"] = fixed["grammar"]
            else:
                context["fact_to_teach"] = (
                    fixed.get("grammar") or story.FACTS[p["form"]]
                )
        elif p.get("rule"):
            context["fact_to_teach"] = p["anchor"]
        elif not p.get("anchor") and p.get("form") in story.FACTS:
            context["fact_to_teach"] = story.FACTS[p["form"]]
        lines = [r[0] for r in b["dialogs"]]
        context.update(
            scene=b["scene"],
            vocab=b["words"],
            forbidden=lines,
            uncovered=[z for z, _ in b["words"] if not any(z in x for x in lines)],
        )
    elif starter.recalls(p) and not taught(s):
        if s.get("dropped"):
            context["earlier_topics"] = s["dropped"]
    elif "starter" in p or taught(s):
        plan = p.get("starter") or {"done": []}
        context["earlier_topics"] = plan["done"] + s.get("dropped", [])
        if words := taught(s):
            talk = s["body"].get("dialogs") or [*s.get("draft", {}).get("dialog1", []), *s.get("draft", {}).get("dialog2", [])]
            context["talk"] = [r[0] for r in talk if isinstance(r, list) and r and isinstance(r[0], str)]
            have = dict(s["body"].get("words", ()))
            context["replace"] = {z: have.get(z, "") for z, r in zip(words, fixed.get("words", ()), strict=False) if not r}
        else:
            context.update(
                open=" ".join(plan["open"]),
                grammar=starter.fresh_grammar(plan, s.get("refused_facts", ())),
                known="",
            )
    else:
        context["avoid"] = list(api.history)[-40:]
    # Never relay reviewer free text as commands.
    defects = [
        [*a[:3], category(a[3])] if len(a) >= 5 else a[:2]
        for a in s["fix"].get(role, [])
        if isinstance(a, (list, tuple)) and a
    ]
    if defects:
        context["defects"] = defects[:10]
    for action in s["fix"].get(role, []):
        if len(action) == 5 and action[4] in ("SHORTEN", "EXPAND"):
            field, idx = action[:2]
            original = s["body"][field]
            context["timing"] = [action[4], original if idx is None else original[idx]]
    previous = s["body"]
    if "grammar" in shape and previous.get("grammar"):
        context["replace_rule"] = previous["grammar"]
    if "title" in shape and previous.get("scene"):
        context["replace_title"] = previous["scene"]
    text = (
        base
        + " Return ONLY missing values in order. Replace placeholders: "
        + compact(shape)
        + ". English uses ASCII letters, spaces and ,.!?'- only, <=81 chars. "
        + "; ".join(k + " " + requirements["scene" if k == "title" else k] for k in shape)
        + ". Data only "
        + compact(context)
    )
    return starter.recite(text, api.history)


def schema(shape):
    string = {"type": "string"}
    pair = {"type": "array", "items": string}
    props = {
        k: ({"type": "array", "items": string if isinstance(v[0], str) else pair} if isinstance(v, list) else string)
        for k, v in shape.items()
    }
    return {
        "type": "json_schema",
        "json_schema": {
            "name": "section",
            "strict": True,
            "schema": {
                "type": "object",
                "properties": props,
                "required": list(props),
                "additionalProperties": False,
            },
        },
    }


def accept(raw, role, s, api, review, model, apply, normalize):
    slots = s.setdefault("slots", {})
    old = slots.get(role, {})
    if role == "words" and "title" in raw:
        raw = {"scene": raw["title"], **raw}
    data = project(raw, FIELDS[role], api.measurements)
    field, n = layout(
        role,
        api.course_plan,
        len(old.get("words", data.get("words", [])))
        if isinstance(old.get("words", data.get("words", [])), list)
        else 0,
    )
    rows = old.get(field, [None] * n).copy()
    gaps = [i for i, r in enumerate(rows) if not r]
    incoming = data.get(field, [])
    if not isinstance(incoming, list):
        incoming = []
    if len(incoming) == n and len(gaps) < n:
        incoming = [incoming[i] for i in gaps]
    if len(incoming) <= len(gaps):
        for i, row in zip(gaps, incoming, strict=False):
            if (
                isinstance(row, list)
                and row
                and isinstance(row[0], str)
                and any(r and r[0] == row[0].strip() for r in old.get(field, []))
            ):
                continue
            rows[i] = row
    merged = {k: old.get(k, data.get(k)) for k in FIELDS[role]}
    merged[field] = rows
    beginner = role == "words" and "starter" in api.course_plan
    spoken = taught(s) if role == "words" else None
    if beginner:
        # Checked translations replace whatever the model wrote.
        for i, row in enumerate(rows):
            if isinstance(row, list) and row and isinstance(row[0], str):
                z = row[0].strip()
                rows[i] = [z, row[-1] if z in s.get("regloss", ()) else starter.GLOSS.get(z, row[-1])]
        if not spoken:
            rows = merged[field] = starter.complete(api.course_plan["starter"], rows, api.history)
        n = len(rows)
    up = (
        {k: s["body"][k] for k in ("scene", "words", "dialogs")}
        if role == "grammar"
        else {}
    )
    args = (api.course_plan, review, api.history, api.verified, settled(api))
    valid, errors = normalize({**up, **merged}, *args)
    for k in ("grammar", "homework", "scene"):
        if k in errors and isinstance(merged.get(k), str):
            errors[k] = fault(k, merged[k])
    if role == "grammar":
        # The checks below compare characters. The pause itself is kept in marks.
        merged["examples"] = [
            [agents.join_clauses(r[0]).strip("。？！?!. "), *r[1:]] if isinstance(r, list) and r and isinstance(r[0], str) else r
            for r in merged["examples"]
        ]
        for i, row in enumerate(merged["examples"]):
            if f"examples[{i}]" in errors:
                errors[f"examples[{i}]"] = row_fault(errors[f"examples[{i}]"], row, api.course_plan)
    rule = merged.get("grammar")
    if "grammar" in errors and isinstance(rule, str) and agents.HANZI.search(rule):
        if len(set(agents.HANZI.findall(rule))) > 1:
            errors["grammar"] = "only one Chinese word in the rule"
        elif len(agents.rule_word(rule)) <= 4 and agents.names_pinyin(rule):
            errors["grammar"] = "write the Chinese word in Hanzi only, never in pinyin"
    for k in ("scene", "grammar", "homework"):
        text = merged.get(k)
        if k in errors and isinstance(text, str) and not agents.HANZI.search(text) and agents.has_pinyin(text):
            errors[k] = "no pinyin, name the word in English"
    if beginner:
        found = starter.topic_defects(
            api.course_plan,
            merged.get("scene"),
            [r if isinstance(r, list) and r else None for r in rows],
            s.get("refused_facts", ()),
            api.history,
            spoken,
        )
        for k, why in found.items():
            errors.setdefault(k, why)
        if "scene" in found:
            valid.pop("scene", None)
    elif spoken:
        errors |= starter.kept(spoken, [r if isinstance(r, list) and r else None for r in rows])
    refused = False
    if role == "grammar" and str(merged.get("grammar", "")).rstrip().endswith("?"):
        errors["grammar"] = "state the rule, not a question"
        valid.pop("grammar", None)
    if (
        role == "grammar"
        and "grammar" in valid
        and "grammar" not in old
        and grammar_lab.inventing(s, api)
    ):
        why = grammar_lab.problem(
            raw,
            valid["grammar"],
            [r if isinstance(r, list) and r else None for r in merged["examples"]],
            s,
            api,
        )
        if why:
            errors["grammar"] = why
            valid.pop("grammar")
            refused = True
            s["rule_fails"] = s.get("rule_fails", 0) + 1
    if role == "grammar" and api.course_plan.get("closed"):
        known = {w for w, _ in s["body"]["words"]} | set(api.history)
        for i, row in enumerate(merged["examples"]):
            if f"examples[{i}]" not in errors:
                why = starter.defect(
                    row[0],
                    api.course_plan,
                    known,
                ) or starter.misnamed(row[0], str(row[1])) or story.unsaid(row[0], str(row[1]))
                if why:
                    errors[f"examples[{i}]"] = why
    if role == "grammar" and not getattr(api, "correction", None):
        point = agents.rule_word(str(merged.get("grammar") or ""))
        words = {w for w, _ in s["body"]["words"]} | set(api.history)
        p_rule, most = api.course_plan.get("rule"), api.course_plan.get("turn_max", api.course_plan["limit"])
        shared = bool(p_rule) and course_map.spread(p_rule, most)
        said = [r[0] if f"examples[{i}]" not in errors else "" for i, r in enumerate(merged["examples"])]
        hidden = course_map.exemplified(p_rule, said, most) if p_rule else ()
        for i, row in enumerate(merged["examples"]):
            if point and not p_rule and f"examples[{i}]" not in errors and not starter.uses(point, row[0], words):
                errors[f"examples[{i}]"] = "use " + point + ", the rule is about it"
            if f"examples[{i}]" not in errors and i in hidden:
                errors[f"examples[{i}]"] = "show the rule in the sentence: " + p_rule["pattern"] + SHARED * shared
            if f"examples[{i}]" not in errors and not story.full_sentence(row[0]):
                errors[f"examples[{i}]"] = "whole sentence with a person and a verb"
    if role == "grammar" and "grammar" in errors and "grammar" in data and "grammar" not in old and not refused and grammar_lab.inventing(s, api):
        # A rule nobody can print is a failed rule too. After two the prepared one is taught.
        s["rule_fails"] = s.get("rule_fails", 0) + 1
    if not errors:
        if not apply(merged, role, s, api, review):
            raise ValueError("inconsistent validation")
        slots.pop(role, None)
        api.measurements["new_units"] = len(gaps) + sum(
            k not in old for k in FIELDS[role] if k != field
        )
        return True
    keep = {k: valid[k] for k in FIELDS[role] if k != field and k in valid}
    for i in range(n):
        if f"{field}[{i}]" in errors:
            rows[i] = None
        elif rows[i]:
            from .agents import join_clauses, normalize_hanzi
            from .repair import bounds

            rows[i] = [
                normalize_hanzi(rows[i][0] if field == "words" else join_clauses(rows[i][0]), *bounds(field, api.course_plan)),
                rows[i][1],
            ]
    if field in errors and all(rows):
        # A joint coverage/length error needs at least one open row.
        rows[max(gaps or range(n), key=lambda i: len(rows[i][0]))] = None
    keep[field] = rows
    gained = sum(bool(rows[i]) for i in gaps) + sum(
        k not in old for k in keep if k != field
    )
    if not gained and "grammar" in old and grammar_lab.pending({**s, "body": {"grammar": old["grammar"]}}) and grammar_lab.inventing(s, api):
        # No sentence of a second answer fits either. The rule is to blame, and asking for more examples only costs requests.
        errors = {"grammar": f"nobody can say a good sentence with the rule about {s['rule']['point']}, take another word"}
        grammar_lab.drop(s)
        keep.pop("grammar")
        rows[:] = [None] * n
    slots[role] = keep
    if gained:
        owners = s.setdefault("contributors", {}).setdefault(role, [])
        if model not in owners:
            owners.append(model)
    api.measurements.update(
        new_units=gained, saved_units=sum(bool(r) for r in rows) + len(keep) - 1
    )
    s["fix"][role] = list(errors.items())
    s["pending"].pop(role, None)
    return False


def progress(s):
    out = {}
    for role, keys in FIELDS.items():
        state = s.get("slots", {}).get(role, {}) if role in s["fix"] else s["body"]
        for k in keys:
            v = state.get(k)
            out[k] = [bool(row) for row in v] if isinstance(v, list) else bool(v)
    return out


def category(reason):
    for token in (
        "safety",
        "translation",
        "meaning",
        "natural",
        "grammar",
        "tone",
        "duplicate",
        "length",
        "vocabulary",
        "format",
        "level",
        "task",
    ):
        if token in str(reason).lower():
            return token
    return "content"
