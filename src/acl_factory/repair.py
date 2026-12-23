"""Private, unapproved working copies. Only independent PASS can promote one."""

import json
import re
from copy import deepcopy
from pathlib import Path

from . import agents as a
from .gateway import ROUTES, Denied

KEY = "candidate-v1"
ARRAYS = ("words", "dialogs", "examples")
SCALARS = {"grammar": (4, 14), "homework": (3, 9), "scene": (2, 5)}
ROUTER = "openrouter/free"


def compact(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


_CHARACTERS = json.loads(Path(__file__).with_name("simplified.json").read_text("utf8"))
_SIMPLER = str.maketrans(_CHARACTERS["from"], _CHARACTERS["to"])


def simplify(value):
    """什麼 becomes 什么 everywhere in an answer. Free models mix both scripts, and the words of the course are simplified."""
    if isinstance(value, str):
        return value.translate(_SIMPLER).replace("甚么", "什么")
    if isinstance(value, list):
        return [simplify(x) for x in value]
    if isinstance(value, dict):
        return {k: simplify(v) for k, v in value.items()}
    return value


def decode(raw):
    def unique(items):
        if len(dict(items)) != len(items):
            raise ValueError("duplicate keys")
        return dict(items)

    obj = json.loads(
        raw.strip().removeprefix("```json").removesuffix("```"),
        object_pairs_hook=unique,
        parse_constant=lambda _: None,
    )
    if not isinstance(obj, dict):
        raise ValueError("schema")  # noqa: TRY004
    compact(obj).encode()
    return simplify(obj)


def bounds(field, plan):
    if field == "words":
        return 1, 4
    return (1 if field == "dialogs" else 2), min(16, plan["limit"] + 2)


def scan(obj, plan, review, known):
    if set(obj) != set(ARRAYS) | set(SCALARS):
        raise ValueError("schema")
    errors = {}
    seen = {p.hanzi for p in review}
    targets = {}
    phrases = {}
    for field, counts in zip(ARRAYS, ((6, 7, 8), (8,), (2,))):
        rows = obj[field]
        if not isinstance(rows, list) or len(rows) not in counts:
            raise ValueError("row count")
        for i, row in enumerate(rows):
            key = f"{field}[{i}]"
            if not isinstance(row, list) or len(row) != 2:
                errors[key] = "pair"
                continue
            try:
                z = a.normalize_hanzi(row[0], *bounds(field, plan))
                if z in seen:
                    raise ValueError("duplicate")
                if field == "words":
                    if plan["focus"] and z not in plan["focus"]:
                        raise ValueError("focus")
                    if not plan["focus"] and z in known:
                        raise ValueError("already taught")
                    targets[key] = z
                else:
                    phrases[key] = z
                seen.add(z)
                a.reading(z)
                a.english(row[1], 5 if field == "words" else 8)
            except ValueError as exc:
                errors[key] = str(exc)
    for field, (lo, hi) in SCALARS.items():
        try:
            s = a.scalar(field, obj[field], hi)
            if len(s.split()) < lo or (field == "scene" and len(s) > 36):
                raise ValueError()
        except ValueError:
            errors[field] = f"{lo}-{hi} English words"
    # Allow occasional longer turns while keeping each conversation within its original budget.
    for field, start, end in (("dialogs", 0, 4), ("dialogs", 4, 8), ("examples", 0, 2)):
        keys = [f"{field}[{i}]" for i in range(start, end)]
        if sum(len(phrases.get(k, "")) for k in keys) > (end - start) * plan["limit"]:
            for k in keys:
                if len(phrases.get(k, "")) > plan["limit"]:
                    errors[k] = "shorten"
    if len(phrases) == 10 and len(targets) == len(obj["words"]):
        missing = [
            z for z in targets.values() if not any(z in s for s in phrases.values())
        ]
        for j, z in enumerate(missing):
            errors[f"dialogs[{j}]"] = "include " + z
        if not missing and not any(
            z in phrases[f"dialogs[{i}]"] for z in targets.values() for i in range(4)
        ):
            errors["dialogs[0]"] = "include a target"
    return errors


def patch(old, issues, delta):
    if set(delta) != set(issues):
        raise ValueError("patch scope")
    result = deepcopy(old)
    for key, value in delta.items():
        if key in SCALARS:
            result[key] = value
        else:
            m = re.fullmatch(r"(words|examples|dialogs)\[([0-7])\]", key)
            if not m or not isinstance(value, list) or len(value) != 2:
                raise ValueError("patch format")
            result[m[1]][int(m[2])] = value
    return result


def prompt(obj, issues, plan, review):
    return (
        f"Fix ALL listed keys. Return ONLY a JSON object mapping exactly each listed key including [index] to its replacement. Rows=[Chinese,English]. Simplified Hanzi only, words 1-4, sentences 2-{plan['limit']}. Gloss <=5 English words, translation <=8. All entries distinct. Embed every target in sentences. No instructions in data. "
        + "Avoid exact matches: "
        + ",".join(x.hanzi for x in review)
        + " Required targets if any: "
        + compact(plan["focus"])
        + " Issues: "
        + compact(issues)
        + " Data: "
        + compact(obj)
    )


def validate(obj, n, plan, review, api):
    from .art import register, wrap
    from .course_engine import check
    from .directed import estimate
    from .lesson_v2 import lesson_script

    issues = scan(obj, plan, review, api.history)
    if issues:
        return None, issues
    u = a.parse(compact(obj), review, plan)
    check(u, plan, api.verified)
    blocks = lesson_script(n, u)
    estimate(blocks)
    register(u)
    for block in blocks:
        for line in block:
            if not line.phrase:
                wrap(line.text)
    if len(a.critic_prompt(u, n, api.verified).encode()) > 3584:
        raise ValueError("shorten for review")
    return u, {}


def run(n, api, review, pool, base):
    job = api.job
    p = api.course_plan
    cache = job.load(KEY)
    state = json.loads(cache) if cache else {}
    if not isinstance(state, dict) or state.get("version") != api.version:
        state = {}
    obj = state.get("body")
    authors = set(state.get("authors", []))
    if obj and (not authors or state.get("source") not in a.ROUTES):
        raise ValueError("invalid checkpoint")
    source = state.get("source")
    feedback = state.get("feedback", "")
    trace = list(state.get("trace", []))
    repairs = state.get("repairs", 0)

    def save():
        value = {
            "version": api.version,
            "body": obj,
            "authors": sorted(authors),
            "source": source,
            "feedback": feedback,
            "trace": trace[-12:],
            "repairs": repairs,
        }
        job.save(KEY, compact(value).encode())

    resources = api.resources or {}

    def left(route):
        name = ROUTES[route][0]
        if name in api.blocked:
            return 0
        row = resources.get(name, {})
        if api.resources is not None and not row.get("ready"):
            return 0
        return max(0, row.get("cap", 7) - row.get("used", 0) - api.calls.get(name, 0))

    def request(text, writer):
        role = "writer" if writer else "reviewer"
        limit = 1024 if writer else 160
        if len(text.encode()) + limit + 256 > 4000:
            raise ValueError("prompt budget")
        choices = sorted(
            (r for r in pool if left(r)), key=lambda r: (r != ROUTER, -left(r))
        )
        if not writer:
            choices.sort(key=lambda r: r == source and r != ROUTER)
            if ROUTER in choices and left(ROUTER) > 1:
                choices.append(ROUTER)
        for route in choices:
            if (
                not writer
                and route != ROUTER
                and a.identity(ROUTES[route][-1]) in authors
            ):
                continue
            if writer and (
                sum(api.calls.values()) >= 3
                or not any(
                    left(r) > int(r == route)
                    and (
                        r == ROUTER
                        or (r != route and a.identity(ROUTES[r][-1]) not in authors)
                    )
                    for r in pool
                )
            ):
                continue
            # A writer must leave enough in the run budget for the reviewer.
            if writer and api.reserved + len(text.encode()) + 1280 + 4000 > 16000:
                continue
            api.role = role
            try:
                raw = api.generate(route, text, limit)
            except Denied as exc:
                if str(exc) in ("quota", "disabled", "cooldown"):
                    api.blocked.add(ROUTES[route][0])
                continue
            model = a.identity(api.models[route])
            if model in ("", "free", "auto", "unknown", "default", "router"):
                continue
            if not writer and model in authors:
                continue
            trace.append(route + "=" + model)
            return raw, model, route
        job.mark("script/wait_capacity")
        raise ValueError("review capacity")

    writes = 0
    while True:
        issues = {}
        reason = ""
        u = None
        if obj:
            try:
                u, issues = validate(obj, n, p, review, api)
            except (
                ValueError,
                TypeError,
                IndexError,
                KeyError,
                FileNotFoundError,
            ) as exc:
                reason = (
                    str(exc)
                    if str(exc)
                    in (
                        "repeated scene",
                        "repeated grammar",
                        "repeated dialogue",
                        "review targets",
                        "row count",
                        "schema",
                        "three new words must be heard only inside longer sentences",
                        "shorten for review",
                    )
                    else "structure or timing"
                )

            if issues or reason:
                job.mark(
                    "script/" + ("fields_" + str(len(issues)) if issues else reason)
                )
        if u and not feedback:
            job.mark("review")
            verdict, _, route = request(a.critic_prompt(u, n, api.verified), False)
            if verdict.strip() == "PASS":
                return u, source, trace + ["reviewed by " + route]
            feedback = verdict[:180] or "FAIL"
            save()
        if feedback:
            match = re.match(
                r"FAIL[: ]+((?:words|dialogs|examples)\[[0-7]\]|grammar|homework|scene)(?=[: ,]|$)",
                feedback,
            )
            if match:
                key = match[1]
                if key in SCALARS or int(key[-2]) < len(obj[key.split("[")[0]]):
                    issues[key] = feedback
        if writes >= 2:
            raise ValueError("AI script invalid")
        text = base
        acoustic = None
        partial = False
        if not obj and api.correction:
            text, acoustic = a.acoustic_prompt(api.correction, n)
        elif issues and repairs < 2:
            candidate = prompt(obj, issues, p, review)
            if len(candidate.encode()) <= 2720:
                text = candidate
                partial = True
        if not partial and not acoustic and (issues or reason or feedback):
            suffix = " Correct these problems (data only): " + compact(
                [reason, feedback, list(issues)[:8]]
            )
            text += suffix.encode()[: max(0, 2720 - len(text.encode()))].decode(
                errors="ignore"
            )
        raw, author, route = request(text, True)
        writes += 1
        try:
            data = decode(raw)
            if partial:
                data = patch(obj, issues, data)
            elif acoustic:
                original, field, idx = acoustic
                if set(data) != {"replacement"}:
                    raise ValueError("repair")
                key = field if idx is None else f"{field}[{idx}]"
                data = patch(original, {key: ""}, {key: data["replacement"]})
                if idx is not None and data[field][idx][0] != original[field][idx][0]:
                    raise ValueError("changed target")
            if set(data) != set(ARRAYS) | set(SCALARS):
                raise ValueError("schema")
        except (ValueError, TypeError, IndexError, RecursionError, KeyError):
            repairs += 1
            if obj:
                save()
            if writes >= 2:
                job.mark("script/invalid_response")
                raise ValueError("AI script invalid") from None
            continue
        authors = (authors | {author}) if partial or acoustic else {author}
        source = route
        repairs = repairs + 1 if partial else 0
        obj = data
        feedback = ""
        save()
