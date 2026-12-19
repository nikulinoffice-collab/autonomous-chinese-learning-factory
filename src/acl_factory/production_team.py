"""Use the pilot's role identities for the complete course, with production contracts."""

import json
from hashlib import sha256
from pathlib import Path

from .agents import OFFSETS, ROUTES
from .directed import render_directed
from .lesson_v2 import ENDS, TITLES, course, write_copy
from .roles import ORDER


def produce(out: Path, n: int, day: str):
    state = {}
    from .memory import approved
    from .recovery import current

    job = current.get()
    if not 1 <= n <= 30:
        raise ValueError("course range")
    u, source, trace = approved(job) if job else write_copy(n, day)
    lessons = course()
    lesson = lessons[n - 1]
    if not 1 <= n <= len(lessons):
        raise ValueError("course range")
    state["director"] = {"day": day, "lesson": lesson.lesson_id, "duration": ENDS[-1]}
    state["manager"] = {
        "previous": [
            lessons[i - 1].lesson_id for i in (n - d for d in OFFSETS if n > d)
        ],
        "next": lessons[n].topic if n < len(lessons) else None,
    }
    state["resources"] = {
        "allow": [r for r in ROUTES if not r.startswith("cf/")],
        "max_calls": 4,
    }
    if job:
        sources = {p.hanzi for p in u.review}
        state["manager"]["previous"] = [
            lessons[i].lesson_id
            for i, x in enumerate(job.history)
            if sources.intersection(row[0] for row in x["record"]["introduced"])
        ]
    state["recovery"] = {"fallback": "defer", "max_attempts": 2}
    state["research"] = {p.hanzi: [p.pinyin, p.gloss] for p in u.words}
    if not 6 <= len(state["research"]) <= 8 or not all(
        all(x) for x in state["research"].values()
    ):
        raise ValueError("source")
    state["strategy"] = {"topic": lesson.topic, "sections": TITLES}
    state["teacher"] = {
        "targets": [p.gloss for p in u.words],
        "prior": [p.hanzi for p in u.review],
    }
    state["pedagogy"] = {"min_turns": 20, "listening": "hide until response"}

    trace = list(trace)
    print("script", n, "source", source, "decisions", trace, flush=True)
    source = render_directed(out, n, u, source, trace)
    print("lesson", n, "source", source, "decisions", trace, flush=True)
    state["writer"] = {
        "source": source,
        "story": u.scene,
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
    allowed = {p.hanzi for p in u.approved}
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
        "voices": info["speakers"] == ["orpheus", "luna", "zm_yunxi"],
        "review": bool(trace and trace[-1].startswith("reviewed by ")),
        "listening_present": any(
            x["section"] == TITLES[6] and x["hidden"] and x["pause"] >= 4
            for x in script
        ),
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
