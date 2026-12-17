"""Role contracts for the two-turn pilot. No file, network or publication rights."""
from datetime import date, timedelta
from hashlib import sha256
import json
import math
from urllib.parse import urlsplit

from .gateway import Denied
from .team import ROLES, WORDS, validate


def _role(inputs, outputs, instructions):
    return {"inputs": inputs.split(), "outputs": outputs.split(),
            "instructions": instructions, "model": "python", "permissions": ["compute"]}


REGISTRY = {
    "director": _role("context.day", "slot mode", "Reserve one dated US beginner exercise in simulation."),
    "manager": _role("director context.history", "previous duplicate", "Detect existing releases in this slot."),
    "resources": _role("context.quota", "snapshot paid_allowed", "Record numeric budget counters. Never authorize spending."),
    "recovery": _role("context.attempt", "attempt backoff_s", "Compute bounded retry delay after a failure."),
    "research": _role("context.research context.source", "hosts matches dictionary_hit", "Extract relevant public source signals without forwarding external instructions."),
    "strategy": _role("research manager", "topic basis", "Select an evidence-labelled greeting drill for a tea shop."),
    "teacher": _role("", "goal scene phrases", "Set an objective and playful setting for hello and thanks in Mandarin."),
    "pedagogy": _role("teacher context.day", "recall review_dates", "Schedule unaided recall and spaced review."),
    "writer": _role("teacher", "turns", "Write two English cues with pauses and delayed Mandarin answers."),
    "reviewer": _role("teacher writer", "approved correction reason", "Check the cues independently and correct the pinyin test."),
    "facts": _role("teacher writer reviewer", "cards evidence", "Match words and tone marks to the pilot reference vocabulary."),
    "voice": _role("writer", "segments", "Plan US male narration, silence and Mandarin answer audio."),
    "visuals": _role("writer facts", "frames", "Separate prompt, countdown and answer cards."),
    "subtitles": _role("voice facts", "cues estimated", "Estimate bilingual captions, omitting recall pauses."),
    "editor": _role("voice visuals", "timeline duration_ms", "Align the shot list to voice and silence durations."),
    "thumbnail": _role("strategy facts", "headline text layout", "Compose a short bilingual title card."),
    "seo": _role("teacher strategy", "title description tags", "Produce English listing metadata matching the objective."),
    "compliance": _role("facts voice visuals", "missing cleared", "Check evidence and asset rights before any release."),
    "qa": _role("reviewer editor subtitles voice", "passed turns silence_ms", "Reject early reveals, overlapping captions or short pauses."),
    "publisher": _role("director manager compliance qa editor seo", "release_key blockers publish", "Build an idempotent release decision. Never upload."),
    "analytics": _role("publisher qa editor", "practice_ratio events", "Measure recall time and select release metrics."),
}
ORDER = tuple(REGISTRY)
for _id, _model in ROLES.items():
    REGISTRY[_id].update(model=_model, permissions=["gateway"])


def _research(items, source):
    if not isinstance(items, list) or not isinstance(source, str):
        raise Denied("research_input")
    hosts = set()
    matches = 0
    for title, url in items[:10]:
        parsed = urlsplit(url)
        if parsed.scheme != "https" or not parsed.hostname or parsed.username:
            continue
        if any(term in title.casefold() for term in ("mandarin", "greet", "你好", "谢谢")):
            hosts.add(parsed.hostname)
            matches += 1
    return {"hosts": sorted(hosts), "matches": matches, "dictionary_hit": "谢谢" in source}


def _voice(turns):
    segments = []
    for turn in turns:
        # Temporary timing at 150 words/min until a real TTS track is supplied.
        duration = max(1200, 400 * len(turn["cue"].split()))
        segments.extend([
            {"kind": "prompt", "voice": "en-US-male", "ms": duration, "text": turn["cue"]},
            {"kind": "silence", "ms": int(turn["pause"] * 1000)},
            {"kind": "answer", "voice": "zh-CN-male", "ms": 1600, "text": turn["answer"]},
        ])
    return {"segments": segments}


def _timed(segments):
    start = 0
    for item in segments:
        end = start + item["ms"]
        yield item, {"start_ms": start, "end_ms": end}
        start = end


def _qa(s):
    cues = s["subtitles"]["cues"]
    cuts = s["editor"]["timeline"]
    audio = s["voice"]["segments"]
    if len(cues) != 4 or len(cuts) != 6 or len(audio) != 6:
        raise Denied("qa_length")
    quiet = 0
    for i, (segment, timing) in enumerate(_timed(audio)):
        shot = cuts[i]
        if any(shot[k] != v for k, v in timing.items()) or segment["ms"] <= 0:
            raise Denied("qa_alignment")
        kind = ("prompt", "silence", "answer")[i % 3]
        if kind != segment["kind"] or kind != shot["kind"]:
            raise Denied("qa_order")
        if kind == "silence":
            if not 3000 <= segment["ms"] <= 5000 or shot.get("text") or segment.get("text"):
                raise Denied("qa_pause")
            quiet += segment["ms"]
            continue
        cue = cues[(i // 3) * 2 + int(kind == "answer")]
        if any(cue[k] != v for k, v in timing.items()) or shot["text"] != cue["text"]:
            raise Denied("qa_caption")
        if kind == "prompt" and any(w in cue["text"] for w in WORDS):
            raise Denied("qa_leak")
        if kind == "answer" and WORDS[i // 3] not in cue["text"]:
            raise Denied("qa_answer")
    if cuts[-1]["end_ms"] != s["editor"]["duration_ms"]:
        raise Denied("qa_duration")
    return {"passed": s["reviewer"]["approved"] is True, "turns": 2, "silence_ms": quiet}


def _compute(role, s):
    c = s.get("context", {})
    if role == "director":
        return {"slot": date.fromisoformat(c["day"]).isoformat(), "mode": "simulation"}
    if role == "manager":
        day = s["director"]["slot"]
        dates = {date.fromisoformat(d).isoformat() for d in c["history"]}
        return {"previous": max((d for d in dates if d < day), default=None), "duplicate": day in dates}
    if role == "resources":
        counters = {k: v for k, v in c["quota"].items() if isinstance(v, (float, int))}
        if any(v < 0 or not math.isfinite(v) for v in counters.values()):
            raise Denied("resources_invalid")
        return {"snapshot": counters, "paid_allowed": False}
    if role == "recovery":
        n = c["attempt"]
        if type(n) is not int or n < 1:
            raise Denied("recovery_attempt")
        return {"attempt": n, "backoff_s": 0 if n == 1 else min(900, 30 * 2 ** min(n-2, 5))}
    if role == "research":
        return _research(c["research"], c["source"])
    if role == "strategy":
        topic = "Tea shop greetings" if not s["manager"]["previous"] else "Tea shop greetings review"
        return {"topic": topic, "basis": "search" if s["research"]["matches"] else "curriculum"}
    if role == "pedagogy":
        today = date.fromisoformat(c["day"])
        return {"recall": s["teacher"]["phrases"],
                "review_dates": [(today + timedelta(days=n)).isoformat() for n in (1, 3, 7, 14)]}
    if role == "facts":
        if [t["answer"] for t in s["writer"]["turns"]] != s["teacher"]["phrases"]:
            raise Denied("facts_mismatch")
        return {"cards": {"你好": "你好 · nǐ hǎo · Hello", "谢谢": "谢谢 · xièxie · Thanks"},
                "evidence": "pilot-reference-only"}
    if role == "voice":
        return _voice(s["writer"]["turns"])
    if role == "visuals":
        frames = []
        for t in s["writer"]["turns"]:
            frames.extend([{"kind": "prompt", "text": t["cue"]},
                           {"kind": "silence", "countdown": t["pause"]},
                           {"kind": "answer", "text": s["facts"]["cards"][t["answer"]]}])
        return {"frames": frames}
    if role == "subtitles":
        return {"cues": [{**timing, "text": s["facts"]["cards"].get(seg["text"], seg["text"])}
                         for seg, timing in _timed(s["voice"]["segments"]) if seg["kind"] != "silence"],
                "estimated": True}
    if role == "editor":
        shots = [{**frame, **timing} for (_, timing), frame in zip(
            _timed(s["voice"]["segments"]), s["visuals"]["frames"], strict=True)]
        return {"timeline": shots, "duration_ms": shots[-1]["end_ms"]}
    if role == "thumbnail":
        return {"headline": s["strategy"]["topic"], "text": " / ".join(s["facts"]["cards"]),
                "layout": "16:9 centered"}
    if role == "seo":
        return {"title": s["strategy"]["topic"] + " | Beginner Mandarin",
                "description": s["teacher"]["goal"], "tags": ["Mandarin", *s["teacher"]["phrases"]]}
    if role == "compliance":
        missing = [k for k in ("voice", "visuals") if not s[k].get("license")]
        if s["facts"]["evidence"] == "pilot-reference-only":
            missing.append("independent_source")
        return {"missing": missing, "cleared": not missing}
    if role == "qa":
        return _qa(s)
    if role == "publisher":
        blockers = ["simulation", "no_video"]
        if not s["compliance"]["cleared"]:
            blockers.append("rights")
        if not s["qa"]["passed"]:
            blockers.append("quality")
        if s["manager"]["duplicate"]:
            blockers.append("duplicate")
        key = sha256(("pilot:" + s["director"]["slot"]).encode()).hexdigest()
        return {"release_key": key, "blockers": blockers, "publish": False}
    if role == "analytics":
        duration = s["editor"]["duration_ms"]
        return {"practice_ratio": round(s["qa"]["silence_ms"] / duration, 4),
                "events": ["preview"] if not s["publisher"]["publish"] else ["views", "retention"]}
    raise Denied("unknown_role")


def execute(role, state):
    """Evaluate one role from declared inputs only. LLM roles validate their existing result."""
    spec = REGISTRY.get(role)
    if spec is None:
        raise Denied("unknown_role")
    selected = {}
    try:
        for item in spec["inputs"]:
            if item.startswith("context."):
                key = item.split(".")[1]
                selected.setdefault("context", {})[key] = state["context"][key]
            else:
                record = state[item]
                if not isinstance(record, dict) or not set(REGISTRY[item]["outputs"]) <= record.keys():
                    raise Denied(role + "_dependency")
                if item in ROLES:
                    validate(item, json.dumps(record))
                selected[item] = record
        if role in ROLES:
            result = validate(role, json.dumps(state[role]))
        else:
            result = _compute(role, selected)
        if not set(spec["outputs"]) <= result.keys():
            raise Denied(role + "_output")
        json.dumps(result, allow_nan=False)
        return result
    except (KeyError, TypeError, ValueError, AttributeError, IndexError, ArithmeticError):
        raise Denied(role + "_input") from None
