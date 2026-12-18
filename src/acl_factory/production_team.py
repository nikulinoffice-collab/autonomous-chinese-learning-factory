"""Use the pilot's role identities for the complete course, with production contracts."""

import json
from hashlib import sha256
from pathlib import Path

from .directed import render_directed
from .lesson_v2 import ENDS, ROUTES, TITLES, course, local_copy, write_copy
from .roles import ORDER


def produce(out: Path, n: int, day: str):
    state = {}
    lessons = course()
    lesson = lessons[n - 1]
    if not 1 <= n <= len(lessons):
        raise ValueError("course range")
    state["director"] = {"day": day, "lesson": lesson.lesson_id, "duration": ENDS[-1]}
    state["manager"] = {
        "previous": [lessons[i - 1].lesson_id for i in lesson.review],
        "next": lessons[n].topic if n < len(lessons) else None,
    }
    state["resources"] = {"allow": list(ROUTES), "max_calls": 4}
    state["recovery"] = {"fallback": local_copy(n), "max_attempts": 2}
    state["research"] = {p.hanzi: [p.pinyin, p.gloss] for p in lesson.phrases}
    if len(state["research"]) != 2 or not all(
        all(x) for x in state["research"].values()
    ):
        raise ValueError("source")
    state["strategy"] = {"topic": lesson.topic, "sections": TITLES}
    state["teacher"] = {
        "targets": [p.gloss for p in lesson.phrases],
        "prior": lesson.review,
    }
    state["pedagogy"] = {"min_turns": 20, "listening": "hide until response"}
    copy, source, trace = write_copy(n, day)
    trace = list(trace)
    print("script", n, "source", source, "decisions", trace, flush=True)
    source = render_directed(out, n, copy, source, trace)
    print("lesson", n, "source", source, "decisions", trace, flush=True)
    state["writer"] = {
        "source": source,
        "story": copy if source != "local" else state["recovery"]["fallback"],
    }
    script = json.loads((out / "script.json").read_text())
    info = json.loads((out / "review.json").read_text())
    state["reviewer"] = {
        "decisions": trace,
        "opening": [x["spoken"] for x in script[:3]],
    }
    spoken = " ".join(state["reviewer"]["opening"])
    if (
        lesson.topic not in spoken
        or f"lesson {n}." not in spoken
        or "welcome" not in spoken
    ):
        raise ValueError("opening")
    state["facts"] = sorted(
        {x["spoken"] for x in script if x["direction"] in ("model", "slow")}
    )
    allowed = {p.hanzi for i in (n, *lesson.review) for p in lessons[i - 1].phrases}
    if not set(state["research"]) <= set(state["facts"]) <= allowed:
        raise ValueError("unreviewed phrase")
    state["voice"] = {
        "styles": sorted({x["direction"] for x in script}),
        "voices": info["speakers"],
    }
    state["visuals"] = {
        title: min(x["start"] for x in script if x["section"] == title)
        for title in TITLES
    }
    captions = (out / "lesson.srt").read_text()
    state["subtitles"] = {
        "captions": captions.count("-->"),
        "turns": captions.count("Your turn"),
    }
    state["editor"] = {
        "end": round(script[-1]["speech_end"] + script[-1]["pause"], 1),
        "starts": list(state["visuals"].values()),
    }
    state["thumbnail"] = sha256((out / "cover.png").read_bytes()).hexdigest()
    state["seo"] = {k: info[k] for k in ("title", "description")}
    state["compliance"] = {"review_required": info["status"] == "needs_approval"}
    state["qa"] = {
        "opening": True,
        "turns": state["subtitles"]["turns"] >= state["pedagogy"]["min_turns"],
        "timeline": state["editor"] == {"end": 600, "starts": [0, *ENDS[:-1]]},
        "listening": all(
            x["hidden"]
            for x in script
            if x["section"] == TITLES[6]
            and x["direction"] == "model"
            and x["pause"] >= 4
        ),
    }
    if not all(state["qa"].values()) or not state["compliance"]["review_required"]:
        raise ValueError("review gate")
    state["publisher"] = {"publish": False, "id": info["sha256"]}
    state["analytics"] = {
        "practice_seconds": round(
            sum(x["pause"] for x in script if x["pause"] >= 4), 1
        ),
        "spoken_lines": len(script),
    }
    if tuple(state) != ORDER:
        raise ValueError("role order")
    (out / "roles.json").write_text(json.dumps(state, ensure_ascii=False, indent=2))
    return source
