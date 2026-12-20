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


def catalogue(rows):
    ids = set()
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
            if "response_format" not in r["supported_parameters"]:
                continue
            ids.add(key)
        except (ValueError, KeyError, TypeError, AttributeError, InvalidOperation):
            continue
    return sorted(ids)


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


def choose(api, pool, role, authors, events, avoid):
    review = role == "review"
    choices = []
    for route in pool:
        slots = remaining(api, route)
        if not slots:
            continue
        if not review and not any(
            remaining(api, r) > int(r == route)
            and (r == OR or (r != route and identity(ROUTES[r][-1]) not in authors))
            for r in pool
        ):
            continue
        targets = [ROUTES[route][-1]]
        if route == OR and (review or avoid or events):
            if not hasattr(api, "free_ids"):
                api.free_ids = fetch_free()
            targets = api.free_ids + [OR]
        for key in targets:
            name = identity(key)
            if review and name in authors:
                continue
            if key != OR and name in avoid:
                continue
            if key in api.unavailable:
                continue
            # Prefer independent providers for review, keep the router as fallback.
            rank = score(events, role, name)
            if key == OR and (review or avoid):
                rank -= 25
            if review and route != OR:
                rank += 8
            if not review and route == OR:
                rank += 5
            choices.append((rank, slots, route, key))
    if not choices:
        return None
    return max(choices)[2:]


def invoke(api, route, key, text, role):
    api.role = "reviewer" if role == "review" else "writer"
    api.direct_free = key if route == OR and key != OR else None
    api.structured_review = role == "review"
    limit = {"words": 460, "dialogs": 640, "grammar": 500, "review": 450}[role]
    if len(text.encode()) + 256 + limit > 4000:
        raise ValueError("prompt budget")
    start = time.monotonic()
    api.usage = {}
    try:
        raw = api.generate(route, text, limit)
    except Denied as exc:
        api.unavailable.add(key)
        if str(exc) in (
            "quota",
            "disabled",
            "cooldown",
            "http_401",
            "http_402",
            "http_403",
        ):
            api.blocked.add(ROUTES[route][0])
        raise
    actual = identity(api.models[route])
    if actual in ("", "auto", "free", "unknown", "default", "router"):
        raise Denied("anonymous")
    if key != OR and route == OR and actual != identity(key):
        raise Denied("model mismatch")
    return raw, actual, round((time.monotonic() - start) * 1000)
