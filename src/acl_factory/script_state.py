"""Production policy for independent four-turn checkpoints."""

import time
from . import agents, repair, starter, story


def task(role, s):
    if role == "dialogs":
        return "dialog1" if s.get("dialogue_ok", 1) == 1 else "dialog2"
    return role


def accept(data, s, api, review, apply):
    rows = data.get("dialogs")
    if set(data) != {"dialogs"} or not isinstance(rows, list) or len(rows) != 4:
        raise ValueError("schema")
    other = s.get("dialogue_ok")
    if other is not None:
        previous = s["pending"]["dialogs"]["dialogs"]
        combined = previous[:4] + rows if other == 0 else rows + previous[4:]
        # A failed second half cannot overwrite the checkpoint of the first.
        if apply({"dialogs": combined}, "dialogs", s, api, review):
            return True
        s["dialogue_ok"] = other
        s["pending"]["dialogs"] = {"dialogs": previous}
        return False
    p = api.course_plan
    fixed = []
    for row in rows:
        if not isinstance(row, list) or len(row) != 2:
            raise ValueError("pair")
        z = agents.normalize_hanzi(row[0], *repair.bounds("dialogs", p))
        agents.reading(z)
        fixed.append([z, agents.english(row[1], story.ENGLISH_WORDS)])
    lines = {z for z, _ in fixed}
    words = {w for w, _ in s["body"]["words"]}
    # The writer sees the reason, otherwise the next attempt is a guess.
    if len(lines) != 4:
        raise ValueError("four different turns")
    if sum(map(len, lines)) > 4 * p["limit"]:
        raise ValueError("shorten scene")
    if sum(len(z) >= 2 and z not in words and z not in {r.hanzi for r in review} for z in lines) < 2:
        raise ValueError("need two turns longer than one vocab word")
    # A repetition takes its words from the talks, here nobody has to say given ones.
    if not starter.recalls(p) and not any(w in z and w != z for w in words for z in lines):
        raise ValueError("use vocab words inside longer turns")
    if not starter.recalls(p) and len(words - lines) < 3:
        raise ValueError("too many turns are one vocab word alone")
    from hashlib import sha256

    hashes = {sha256(z.encode()).hexdigest()[:16] for z in lines}
    if any(
        hashes <= set(x["record"].get("course", {}).get("sentences", []))
        for x in api.verified
    ):
        raise ValueError("repeated dialogue")
    s["pending"]["dialogs"] = {"dialogs": fixed + [None] * 4}
    s["dialogue_ok"] = 0
    s["fix"].pop("dialogs", None)
    s["body"].pop("dialogs", None)
    return True


def metrics(data):
    import json

    if not isinstance(data, dict):
        return {}
    choices = data.get("choices")
    c = (
        choices[0]
        if isinstance(choices, list) and choices and isinstance(choices[0], dict)
        else {}
    )
    msg = c.get("message")
    content = msg.get("content") if isinstance(msg, dict) else None
    usage = data.get("usage")
    usage = usage if isinstance(usage, dict) else {}
    details = usage.get("completion_tokens_details")
    reasoning = (
        details.get("reasoning_tokens")
        if isinstance(details, dict)
        else usage.get("reasoning_tokens")
    )
    valid = (
        "stop",
        "length",
        "max_tokens",
        "max_output_tokens",
        "incomplete",
        "error",
        "content_filter",
        "tool_calls",
        "end_turn",
    )
    result = {
        k: c[k] if c.get(k) in valid else None
        for k in ("finish_reason", "native_finish_reason")
    }
    result["reasoning_tokens"] = (
        reasoning if type(reasoning) == int and reasoning >= 0 else None
    )
    result["chars"] = len(content) if isinstance(content, str) else 0
    if result["chars"] in range(1, 5001):
        try:
            obj = json.loads(
                content.strip().removeprefix("```json").removesuffix("```")
            )
            if isinstance(obj, dict):
                result["items"] = sum(
                    len(v) for v in obj.values() if isinstance(v, list)
                )
                if "dialogs" in obj:
                    rows = obj["dialogs"]
                    result["dialog_rows"] = (
                        len(rows) if isinstance(rows, list) else None
                    )
                    result["dialog_shape"] = (
                        "extra_keys"
                        if len(obj) != 1
                        else "row_count"
                        if result["dialog_rows"] != 4
                        else "pair"
                        if not all(
                            isinstance(row, list)
                            and len(row) == 2
                            and all(isinstance(s, str) for s in row)
                            for row in rows
                        )
                        else "four_pairs"
                    )
                else:
                    result["dialog_shape"] = "no_dialogs"
        except (ValueError, RecursionError):
            pass
    return result


def record(s, event, part):
    event["role"] = part
    counts = s.setdefault("cost", {}).setdefault(
        part, dict(tokens=0, unknown=0, calls=0)
    )
    counts["calls"] += int(event["sent"])
    if event["tokens"] is None:
        counts["unknown"] += int(event["sent"])
    else:
        counts["tokens"] += event["tokens"]
    event["cumulative"] = dict(counts)
    failures = s.setdefault("streak", {})
    if event["ok"] and event["code"] != "rejected":
        failures.pop(part, None)
        s.pop("wait_reason", None)
        s.pop("retry_at", None)
        return
    code = event["code"]
    prev = failures.get(part, {})
    count = 1 + (prev.get("count", 0) if prev.get("code") == code else 0)
    failures[part] = dict(code=code, count=count)
    if count >= 3 and not s.get("retry_at"):
        s["wait_reason"] = "repeated_" + code
        s["retry_at"] = int(time.time()) + min(3600, 300 * 2 ** min(count - 3, 4))
