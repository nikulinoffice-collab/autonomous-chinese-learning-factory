"""Budget-aware routing. Never take hosts, prices or credentials from a model."""

import http.client
import json
import re
import time
from decimal import Decimal, InvalidOperation

from .agents import identity
from .gateway import ROUTES, Denied

OR = "openrouter/free"
WEIGHTS = (35, 25, 20, 10, 10)


class Catalogue(list):
    """Keep parameter declarations alongside each vetted free model ID."""


def catalogue(rows):
    ids, thinking = {}, {}
    for r in rows:
        try:
            key = r["id"]
            if not re.fullmatch(r"[a-zA-Z0-9_.-]+/[a-zA-Z0-9_.-]+:free", key):
                continue
            prices = r["pricing"]
            if not {"prompt", "completion"} <= prices.keys() or any(
                Decimal(str(v)) != 0 for v in prices.values()
            ):
                continue
            if "text" not in r["architecture"]["output_modalities"]:
                continue
            if not {"max_tokens", "response_format"}.intersection(
                r["supported_parameters"]
            ):
                continue
            params = r["supported_parameters"]
            if not isinstance(params, list) or not all(
                isinstance(k, str) for k in params
            ):
                continue
            ids[key] = frozenset(params)
            about = r.get("reasoning")
            if isinstance(about, dict) and about.get("mandatory") is True:
                thinking[key] = "low" in (about.get("supported_efforts") or ())
        except (ValueError, KeyError, TypeError, AttributeError, InvalidOperation):
            continue
    result = Catalogue(sorted(ids))
    result.params = ids
    # These refuse a request to answer without thinking. True when they can think briefly.
    result.thinking = thinking
    result.review_only = {
        key for key, params in ids.items() if "response_format" not in params
    }
    return result


def fetch_free():
    conn = http.client.HTTPSConnection("openrouter.ai", timeout=5)
    try:
        conn.request("GET", "/api/v1/models", headers={"Accept": "application/json"})
        res = conn.getresponse()
        if res.status == 200:
            return catalogue(json.loads(res.read(4000000))["data"])
    except (OSError, ValueError, TypeError, KeyError, http.client.HTTPException):
        pass
    finally:
        conn.close()
    return []


def score(events, role, model):
    rows = [e for e in events if e["role"] == role and e["model"] == model][-30:]

    def quality(k):
        vals = [x[k] for x in rows if x.get(k) is not None]
        return (sum(vals) + 1) / (len(vals) + 2)

    return round(
        sum(
            w * quality(k)
            for w, k in zip(
                WEIGHTS, ("ok", "language", "format", "economy", "speed"), strict=True
            )
        ),
        2,
    )


def remaining(api, route):
    name = ROUTES[route][0]
    r = (api.resources or {}).get(name, {})
    if name in api.blocked or not r.get("ready"):
        return 0
    return max(0, r.get("cap", 7) - r.get("used", 0) - api.calls.get(name, 0))


TALKS = ("words", "dialog1", "dialog2")


def choose(api, pool, role, authors, events, avoid):
    from .free_routes import GROQ, TRIED, WRITERS, groq_targets, last_reviewer, weak_reviewer

    review = role == "review"
    smart = getattr(api, "smart", False)
    choices = []
    for route in pool:
        slots = remaining(api, route)
        if not slots:
            continue
        if (
            not review
            and not getattr(api, "defer_review", False)
            and not any(
                remaining(api, r) > int(r == route)
                and (
                    r == OR
                    or (
                        smart
                        and r == GROQ
                        and any(
                            identity(m) not in authors and (route != GROQ or m != GROQ)
                            for m in groq_targets(api)
                        )
                    )
                    or (r != route and identity(ROUTES[r][-1]) not in authors)
                )
                for r in pool
            )
        ):
            continue
        targets = (
            groq_targets(api)
            if smart and route == GROQ
            else [ROUTES[route][-1]]
        )
        if route == OR and (review or avoid or events or getattr(api, "smart", False)):
            if not hasattr(api, "free_ids"):
                api.free_ids = fetch_free()
            targets = api.free_ids + ([] if getattr(api, "smart", False) else [OR])
        for key in targets:
            params = getattr(getattr(api, "free_ids", None), "params", {})
            if key in params and "max_tokens" not in params[key]:
                continue
            if (
                route == OR
                and key in getattr(getattr(api, "free_ids", None), "review_only", ())
                and not (smart and review)
            ):
                continue
            if key in getattr(api, "quarantined", ()):
                continue
            name = identity(key)
            if review and (name in authors or weak_reviewer(name)):
                continue
            if key != OR and name in avoid:
                continue
            if key in api.unavailable:
                continue
            if getattr(api, "smart", False):
                from .free_routes import weight

                if not review and last_reviewer(api, authors, name):
                    continue
                provider = ROUTES[route][0]
                rank = weight(events, role, name, provider)
                if rank is None:
                    continue
                if role in TALKS and name in WRITERS:
                    rank += WRITERS[name] - TRIED * getattr(api, "tried", {}).get(name, 0)
                    if provider == "openrouter" and api.rate_state.get(provider, 0) >= 2:
                        rank -= 12
                    choices.append((rank, slots, route, key))
                    continue
                if role in TALKS:
                    rank -= TRIED * getattr(api, "tried", {}).get(name, 0)
                if key in params and "reasoning" in params[key]:
                    # Thinking that cannot be switched off uses up our short answers.
                    rank -= 28 if key in getattr(api.free_ids, "thinking", ()) else 14
                if route == OR and not review:
                    rank -= 3
                if route != OR and review:
                    rank += 4
                if provider == "cloudflare" and role in ("dialog1", "dialog2"):
                    rank += 6
                if provider == "groq" and review:
                    rank += 24 if key.startswith("qwen/") else 4 if key == GROQ else 14
                if provider == "groq" and not review:
                    # The larger model writes first and Qwen reviews.
                    if key != GROQ:
                        rank += 10 if key.startswith("qwen/") else 12
                    else:
                        rank += 8 if role == "grammar" else -4
                if provider == "openrouter" and api.rate_state.get(provider, 0) >= 2:
                    rank -= 12
            else:
                # Prefer independent providers for review, keep the router as fallback.
                rank = score(events, role, name)
                if getattr(api, "v161", False):
                    from .dialogue_generation import quality

                    rank = quality(events, role, name)
                    rank -= 12 * api.profile.get("routes", {}).get(key, {}).get(
                        "zeros", 0
                    )
                if getattr(api, "split", False):
                    # Short structured tasks favour routes without reasoning. Never
                    # send a rejected optional parameter again on the same model.
                    if key in params and "reasoning" in params[key]:
                        options = (
                            getattr(api, "profile", {}).get("routes", {}).get(key, {})
                        )
                        if not options.get("omit_reasoning"):
                            rank -= 10
                    recent = [
                        e
                        for e in events
                        if e["role"] == role
                        and e["model"] == name
                        and "code" in e
                        and e.get("sent", True)
                    ][-5:]
                    rank -= 12 * sum(
                        e["code"] in ("length", "schema", "fields", "400_output")
                        for e in recent
                    )
                    if key == OR and len(targets) > 1:
                        rank -= 12
                if key == OR and (review or avoid):
                    rank -= 25
                if review and route != OR:
                    rank += 8
                if not review and route == OR:
                    rank += 5
            choices.append((rank, slots, route, key))
    if not choices:
        return None
    route, key = max(choices)[2:]
    if getattr(api, "split", False):
        # A new model must not repeat a known bad toggle on this task.
        api.skip_reasoning_toggle = any(
            e.get("code") == "400_reasoning"
            and (
                (e["role"] == role and not getattr(api, "v161", False))
                or e["model"] == identity(key)
            )
            for e in events
        )
    return route, key


# Per-section output targets. Input is conservatively measured in UTF-8 bytes.
OUTPUT_STEPS = {
    "words": (800, 1200, 1600),
    "dialog1": (800, 1200, 1600),
    "dialog2": (800, 1200, 1600),
    "dialogs": (1500, 2000, 2500),
    "grammar": (1000, 1500, 2000),
    "review": (800, 1200, 1600),
}


INPUT = 4000 - 256  # bytes of a request and tokens of its answer together
ROOM = 7500  # the same with the allowance, for a talk by GPT-OSS on Groq, once the database allows it
SHAPE = 400  # bytes of the form that Groq gets beside the request
THINKING = 4400  # tokens for such a talk. With 2100 nine answers of fourteen were cut off, with 4400 none of twenty.


def roomy(api, key):
    """May this model think longer about this request? Only a whole talk is worth it."""
    return bool(getattr(api, "talking", False) and getattr(api, "room", 4000) >= ROOM and api.groq_model and "gpt-oss" in key)


def output_limit(role, profile, text):
    steps = OUTPUT_STEPS[role]
    if role == "review":
        steps = {
            "qwen/qwen3.8-27b": (480, 800, 1200),
            "openai/gpt-oss-120b": (1200, 1600, 1900),
            "openai/gpt-oss-20b": (1000, 1400, 1800),
        }.get(profile.get("review_model"), steps)
    if role in ("dialog1", "dialog2"):
        steps = {1: (400, 600, 800), 2: (600, 800, 1000)}.get(
            profile.get("repair_count"), steps
        )
    level = min(len(steps) - 1, max(0, profile.get("level", 0)))
    available = INPUT - len(text.encode())
    if available < 1:
        raise Denied("prompt_budget")
    return min(steps[level], available)


def grow(profile, role):
    profile["level"] = min(len(OUTPUT_STEPS[role]) - 1, profile.get("level", 0) + 1)
    profile.pop("lower_limit", None)


# GPT-OSS on Groq thinks before it answers and both share one output limit.
# Short repairs measured up to 300 reasoning tokens, so 150 cut the JSON off.
THINKING_FLOOR = 400


def invoke(api, route, key, text, role):
    api.role = "reviewer" if role == "review" else "writer"
    api.direct_free = key if route == OR and key != OR else None
    api.structured_review = role == "review"
    api.groq_model = None
    if getattr(api, "smart", False):
        if api.structured_review:
            api.profile["review_model"] = key
        if ROUTES[route][0] == "groq":
            api.groq_model = key
    limit = output_limit(role, getattr(api, "profile", {}), text)
    api.roomy = roomy(api, key)
    if (role == "words" or getattr(api, "talking", False)) and api.groq_model and "gpt-oss" in key:
        # The thinking comes on top of the talk.
        limit = min(limit + THINKING_FLOOR, INPUT - len(text.encode()))
    if getattr(api, "edit_limit", 0):
        edit = api.edit_limit * 2 ** min(3, api.profile.get("level", 0))
        if api.groq_model and "gpt-oss" in key:
            edit = max(edit, THINKING_FLOOR)
        limit = min(limit, edit)
    profile = getattr(api, "profile", {}) if route == OR else {}
    params = getattr(getattr(api, "free_ids", None), "params", {}).get(key, ())
    api.reasoning_supported = (
        "reasoning" in params
        and not profile.get("omit_reasoning")
        and not getattr(api, "skip_reasoning_toggle", False)
    )
    # None: this model may be asked not to think at all.
    api.brief_thinking = getattr(getattr(api, "free_ids", None), "thinking", {}).get(key)
    api.plain_json = bool(profile.get("plain_json")) or bool(
        params and "response_format" not in params
    )
    if profile.pop("lower_limit", False):
        profile["lower_used"] = True
        limit = min(limit, 384)
    start = time.monotonic()
    api.usage = {}
    asked = sum(api.calls.values())
    try:
        try:
            api.output_limit = min(THINKING, ROOM - 256 - SHAPE - len(text.encode())) if api.roomy else limit
            raw = api.generate(route, text, api.output_limit)
        except Denied as exc:
            if not api.roomy or str(exc) != "quota" or sum(api.calls.values()) > asked:
                raise
            # Nothing was sent. The minute of Groq has no place for a long request, a normal one may still fit.
            api.roomy, api.output_limit = False, limit
            raw = api.generate(route, text, limit)
    except Denied as exc:
        api.unavailable.add(key)
        if (
            getattr(api, "split", False)
            and str(exc) == "incomplete"
            and api.models.get(route)
        ):
            api.failed_identity = identity(api.models[route])
        if (
            str(exc)
            in (
                "quota",
                "disabled",
                "cooldown",
                "http_401",
                "http_402",
                "http_403",
            )
            and getattr(api, "scope", None) != "model"
        ):
            api.blocked.add(ROUTES[route][0])
        raise
    actual = identity(api.models[route])
    if actual in ("", "auto", "free", "unknown", "default", "router"):
        raise Denied("anonymous")
    if (
        getattr(api, "smart", False)
        and route != OR
        and actual != identity(api.groq_model or ROUTES[route][-1])
    ):
        raise Denied("model mismatch")
    if key != OR and route == OR and actual != identity(key):
        raise Denied("model mismatch")
    return raw, actual, round((time.monotonic() - start) * 1000)
