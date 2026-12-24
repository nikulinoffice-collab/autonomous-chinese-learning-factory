"""Fixed-host GET probes, allowlisted rate signals and evidence-based ranking."""

import http.client
import json
import os
import re
import time

from .quota import _delay, _number

CF = "cf/gemma-4-26b"
CF_MODEL = "@cf/google/gemma-4-26b-a4b-it"
OR = "openrouter/free"
GROQ = "openai/gpt-oss-20b"
REVIEWERS = ("qwen/qwen3.8-27b", "openai/gpt-oss-120b")
# Who writes talks first, before the results of this course say more. No model is indispensable: the next one
# writes when a talk is refused or no answer comes. Measured in December, see docs/SCRIPT_QUALITY.md.
WRITERS = {"gptoss120b": 14, "nemotron35supervl": 8, "gptoss20b": 2, "qwen3827b": 0}
TRIED = 30  # points a model loses for every failed attempt at the same talk
# How long a crowded free model rests after one, two, three refusals in a row. In December Gemma 4 refused every one
# of its requests, GLM 5.3 and Intellect 4 most of theirs. So each of them costs one request a day, not five.
BUSY = (3600, 14400, 86400)
PATIENCE = 900  # seconds a lesson waits for the minute of Groq before somebody weaker is asked
# It approved everything it was shown (6 of 6), a lesson of bare commands too. Its yes says nothing.
WEAK_REVIEWERS = ("nemotron3nano",)


def weak_reviewer(name):
    return str(name or "").startswith(WEAK_REVIEWERS)


def weakly_approved(s):
    """Did this reviewer approve the lesson, or one half of it?"""
    return any(map(weak_reviewer, [s.get("reviewer"), *s.get("review165", {}).get("passed", ())]))


def groq_targets(api):
    """Models of the free Groq account that its own catalogue lists as active."""
    info = getattr(api, "probes", {}).get("groq", {})
    extra = [m for m in REVIEWERS if m in info.get("reviewers", [])]
    return extra + ([GROQ] if info.get("listed", True) else [])


def last_reviewer(api, authors, name):
    """Would this writer use up the last large Groq model able to review the lesson?

    Models of an unfinished section are not owners yet, so they count separately.
    """
    from .agents import identity

    used = set(authors) | set(getattr(api, "drafting", ()))
    large = {identity(m) for m in groq_targets(api) if m != GROQ}
    return name in large - used and not large - used - {name}


def get_metadata(host, path, token):
    conn = http.client.HTTPSConnection(host, timeout=5)
    try:
        conn.request(
            "GET",
            path,
            headers={"Authorization": "Bearer " + token, "Accept": "application/json"},
        )
        res = conn.getresponse()
        if res.status != 200:
            return res.status, {}
        obj = json.loads(res.read(512000))
        return 200, obj if isinstance(obj, dict) else {}
    except (OSError, ValueError, RecursionError, http.client.HTTPException):
        return 0, {}
    finally:
        conn.close()


def probe(name):
    account = os.getenv("CLOUDFLARE_ACCOUNT_ID", "").strip()
    if name == "cloudflare" and not re.fullmatch("[0-9a-fA-F]{32}", account):
        return {"status": 0}
    host, path, var = {
        "cloudflare": (
            "api.cloudflare.com",
            f"/client/v4/accounts/{account}/ai/models/search?per_page=100",
            "CLOUDFLARE_API_TOKEN",
        ),
        "openrouter": ("openrouter.ai", "/api/v1/key", "OPENROUTER_API_KEY"),
        "groq": ("api.groq.com", "/openai/v1/models", "GROQ_API_KEY"),
    }[name]
    token = os.getenv(var, "").strip()
    if not token:
        return {"status": 0}
    started = time.time_ns() // 1000000
    status, body = get_metadata(host, path, token)
    result = {"status": status}
    data = body.get("data")
    if name == "openrouter" and isinstance(data, dict):
        count = data.get("free_model_daily_requests")
        if (
            isinstance(count, dict)
            and all(
                type(count.get(k)) == int and 0 <= count[k] <= 10**8
                for k in ("limit", "used", "remaining")
            )
            and (
                count["used"] + count["remaining"] == count["limit"]
                and 0 < count["limit"] <= 10**8
                and started // 86400000 == time.time_ns() // 86400000000000
            )
        ):
            result.update({k: count[k] for k in ("limit", "used", "remaining")})
            result["sample_ms"] = started
        if type(data.get("is_free_tier")) == bool:
            result["free_tier"] = data["is_free_tier"]
    if name == "groq" and isinstance(data, list):
        result["reviewers"] = [
            m
            for m in REVIEWERS
            if any(
                isinstance(x, dict)
                and x.get("id") == m
                and x.get("active", True) is True
                for x in data
            )
        ]
        result["listed"] = any(
            isinstance(x, dict) and x.get("id") == GROQ and x.get("active", True)
            for x in data
        )
    if name == "cloudflare":
        result["listed"] = (
            body.get("success") is True
            and isinstance(body.get("result"), list)
            and any(
                isinstance(item, dict) and item.get("name") == CF_MODEL
                for item in body["result"]
            )
        )
    print("MM162", name, json.dumps(result, separators=(",", ":")), flush=True)
    return result


def startup():
    for name in ("openrouter", "cloudflare", "groq"):
        probe(name)


def headroom(info):
    if info.get("status") != 200 or not all(
        type(info.get(k)) == int and info[k] >= 0
        for k in ("limit", "used", "remaining")
    ):
        return 0
    if info["limit"] != info["used"] + info["remaining"]:
        return 0
    return max(0, min(45 - info["used"], info["remaining"] - 5))


def check_router(api):
    """Refresh before every subsequent dispatch and whenever a probe is stale."""
    from .quota import Denied

    info = api.probes.get("openrouter", {})
    now = time.time_ns() // 1000000
    observed = info.get("sample_ms", 0)
    if (
        api.calls.get("openrouter")
        or now // 86400000 != observed // 86400000
        or not 0 <= now - observed < 15000
    ):
        info = api.probes["openrouter"] = probe("openrouter")
    if not headroom(info):
        api.blocked.add("openrouter")
        raise Denied("quota")


def prepare(api, pool, routes):
    from .lesson_budget import RemoteLedger

    api.smart = True
    api.probes = {}
    if not isinstance(api.ledger, RemoteLedger):
        return pool
    api.resources = {k: dict(v) for k, v in (api.resources or {}).items()}
    output = []
    for route in pool:
        name = routes[route][0]
        state = api.resources.get(name, {})
        if name == "openrouter" and state.get("enabled"):
            info = api.probes[name] = probe(name)
            api.sync_router = True
            available = min(headroom(info), state.get("available", 45))
            if not available:
                api.blocked.add(name)
                continue
            state["cap"] = min(state["cap"], state["used"] + available)
        if not state.get("ready") or not state.get("enabled"):
            continue
        if name in ("groq", "cloudflare"):
            info = api.probes[name] = probe(name)
            if info["status"] != 200 or not (
                info.get("listed") or (name == "groq" and info.get("reviewers"))
            ):
                api.blocked.add(name)
                continue
        output.append(route)
    return output


def rate(data, headers):
    err = data.get("error") if isinstance(data, dict) else None
    if not isinstance(err, dict):
        err = data if isinstance(data, dict) else {}
    meta = err.get("metadata")
    if not isinstance(meta, dict):
        meta = {}
    raw = meta.get("headers")
    merged = {
        str(k).lower(): v
        for obj in (raw if isinstance(raw, dict) else {}, headers)
        for k, v in obj.items()
    }
    source = meta.get("limit_source")
    if source == "openrouter_free_tier_daily":
        source = "openrouter_free_tier_per_day"
    if source not in (
        "openrouter_free_tier_per_minute",
        "openrouter_free_tier_per_day",
        "upstream_provider_shared_pool",
        "openrouter_key_limit",
        "openrouter_credits",
    ):
        msg = str(err.get("message", ""))[:300].lower()
        if "free-models-per-day" in msg:
            source = "openrouter_free_tier_per_day"
        elif "free-models-per-min" in msg:
            source = "openrouter_free_tier_per_minute"
        elif "temporarily rate-limited upstream" in msg:
            source = "upstream_provider_shared_pool"
        elif meta.get("scope") == "model":
            source = "model"
        else:
            source = "unknown"
    now = time.time()
    value = str(merged.get("x-ratelimit-reset", ""))
    reset = int(value) if re.fullmatch("[0-9]{1,13}", value) else 0
    if reset > 10**11:
        reset /= 1000
    delay = max(_delay(merged.get("retry-after"), now), reset - now)
    return {
        "limit_source": source,
        "rate_limit": _number(merged.get("x-ratelimit-limit")),
        "rate_left": _number(merged.get("x-ratelimit-remaining")),
        "reset_seconds": min(604800, int(delay + 0.999)),
    }


def useful_result(e):
    return int(
        e.get("code") in ("valid", "pass", "part_pass")
        or bool(e.get("new_units"))
        or (
            e.get("code") == "rejected"
            and e.get("role") == "review"
            and e.get("ok") == 1
        )
        or (
            e.get("code") == "fields"
            and e.get("valid_rows", 0) > 0
            and e.get("preserved_rows", 0) > 0
        )
    )


def weight(events, role, model, provider):
    # Evaluate delivery on a route, and usable output across related tasks.

    family = ("dialog1", "dialog2") if role in ("dialog1", "dialog2") else (role,)
    rows = [
        e
        for e in events
        if e.get("sent")
        and e.get("model") == model
        and e.get("role") in family
        and e.get("provider", "zai" if model == "glm47flash" else "openrouter")
        == provider
    ][-10:]
    if provider == "openrouter":
        # Whatever was asked: the model has no place for anybody. Every such request still counts for the day.
        saturated = []
        for e in reversed([e for e in events if e.get("sent") and e.get("model") == model and e.get("provider", provider) == provider]):
            if e.get("http_status") == 200 or e.get("code") in (
                "valid",
                "pass",
                "rejected",
                "length",
                "schema",
                "fields",
            ):
                break
            if e.get("scope") == "model" and e.get("code") in ("quota", "http_429"):
                saturated.append(e.get("epoch", 0))
        if saturated and saturated[0] + BUSY[min(len(saturated), len(BUSY)) - 1] > time.time():
            return None
    # A transport refusal only affects route availability, never pedagogy.
    task_rows = [
        e
        for e in rows
        if e["role"] == role
        and e.get("code") in ("schema", "fields", "length", "valid", "pass", "rejected")
    ]
    repeat = 0
    if task_rows:
        last = task_rows[-1]
        for e in reversed(task_rows):
            if (
                e.get("code") not in ("fields", "schema", "length")
                or e["code"] != last["code"]
                or e.get("issues") != last.get("issues")
                or useful_result(e)
            ):
                break
            repeat += 1
        if repeat >= 3 and last.get("epoch", 0) > time.time() - 900:
            return None
    generated = [
        e
        for e in rows
        if e.get("code")
        in ("valid", "pass", "part_pass", "rejected", "length", "fields", "schema")
    ]
    if (
        len(generated) >= 2
        and all(
            e.get("code") == "length" and not useful_result(e) for e in generated[-2:]
        )
        and generated[-1].get("epoch", 0) > time.time() - 3600
    ):
        return None

    # Neutral prior for unseen models and missing usage. Rejections from
    # transport affect only availability. A valid review may request changes.
    def score(samples):
        values = list(samples)
        return (1 + sum(values)) / (2 + len(values))

    delivery = score(useful_result(e) for e in generated)
    measured = [
        e for e in generated if type(e.get("tokens")) is int and e["tokens"] > 0
    ]
    efficiency = score(useful_result(e) / (1 + e["tokens"] / 1000) for e in measured)
    language = score(
        [
            e["language"]
            for e in events
            if e.get("role") in family
            and e.get("model") == model
            and e.get("language") in (0, 1)
        ][-10:]
    )
    uptime = score(int(e in generated or e.get("http_status") == 200) for e in rows)
    speed = score(
        e["speed"]
        for e in generated
        if isinstance(e.get("speed"), (int, float)) and 0 <= e["speed"] <= 1
    )
    value = 40 * delivery + 25 * efficiency + 20 * language + 10 * uptime + 5 * speed
    waste = sum(
        1
        for e in generated[-4:]
        if not useful_result(e)
        and (e.get("completion_tokens") or 0) > 0
        and (e.get("reasoning_tokens") or 0) > 0.7 * e["completion_tokens"]
    )
    value -= min(24, 12 * waste)
    if repeat >= 2:
        value -= 15
    return round(max(0, min(100, value)), 2)


def account(event, api, name):
    event.update(provider=name, epoch=int(time.time()))
    if name == "openrouter":
        info = api.probes.get(name, {})
        for k in ("remaining", "limit", "used"):
            if k in info:
                event["preflight_" + k] = info[k]
    status = event.get("http_status")
    event["useful"] = useful_result(event) if status == 200 else None
    event["accounting"] = (
        "local"
        if not event["sent"]
        else "rejected"
        if status in (400, 401, 402, 403, 404, 429)
        else "response"
        if status == 200
        else "uncertain"
    )
