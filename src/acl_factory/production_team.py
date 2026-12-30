"""Use the pilot's role identities for the complete course, with production contracts."""

import json
from hashlib import sha256
from pathlib import Path

from .agents import OFFSETS, ROUTES
from .directed import render_directed
from .pathway import lesson_at
from . import advert, order, written
from .lesson_v2 import ENDS, TITLES
from .starter import WORDS

# Keep the release contract independent of the optional Ruflo pilot.
ORDER = (
    "director", "manager", "resources", "recovery", "research", "strategy",
    "teacher", "pedagogy", "writer", "reviewer", "facts", "voice", "visuals",
    "subtitles", "editor", "thumbnail", "seo", "compliance", "qa", "publisher", "analytics",
)


def produce(out: Path, n: int, day: str):
    state = {}
    from .memory import approved
    from .recovery import current

    job = current.get()
    if n < 1:
        raise ValueError("course range")
    u, source, trace = approved(job)
    layout = order.of(u.plan)
    titles = layout.titles if layout else TITLES
    # Where lines are heard without their text: the listening chapter, or the answers from memory.
    hidden = titles[(6 if u.plan.get("tale") else layout.memory) if layout else 6]
    lesson = lesson_at(n)
    topic = u.scene if u.plan else lesson.topic
    state["director"] = {"day": day, "lesson": lesson.lesson_id, "duration": ENDS[-1]}
    state["manager"] = {
        "previous": [lesson_at(i).lesson_id for i in (n - d for d in OFFSETS if n > d)],
        "next": None if u.plan else lesson_at(n + 1).topic,
    }
    state["resources"] = {"allow": [], "max_calls": 0} if written.protected(n) else {
        "allow": [r for r in ROUTES if not r.startswith("cf/")],
        "max_calls": 4,
    }
    if job:
        sources = {p.hanzi for p in u.review} | set((u.plan or {}).get("focus", []))
        state["manager"]["previous"] = [
            lesson_at(i + 1).lesson_id
            for i, x in enumerate(job.history)
            if sources.intersection(row[0] for row in x["record"]["introduced"])
        ]
    state["recovery"] = {"fallback": "defer", "max_attempts": 2}
    state["research"] = {p.hanzi: [p.pinyin, p.gloss] for p in u.words}
    if len(state["research"]) not in WORDS or not all(
        all(x) for x in state["research"].values()
    ):
        raise ValueError("source")
    state["strategy"] = {"topic": topic, "sections": titles}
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
    if topic not in spoken or f"lesson {n}." not in spoken or "welcome" not in spoken:
        raise ValueError("opening")
    state["facts"] = sorted(
        {x["spoken"] for x in script if x["direction"] in ("model", "slow")}
    )
    # The fixed cues of the lessons, such as 请听故事, are not part of this text.
    allowed = {p.hanzi for p in u.approved} | ({p.hanzi for p in order.cues(u)} if layout else set())
    # A light word is not repeated alone: 呢 is heard once and then said inside 你呢, see steps.py.
    heard = set(state["facts"]) | ({x["spoken"] for x in script if x["direction"] == "part"} if layout else set())
    if not set(state["research"]) <= heard or not set(state["facts"]) <= allowed:
        raise ValueError("unreviewed phrase")
    state["voice"] = {
        "styles": sorted({x["direction"] for x in script}),
        "voices": info["speakers"],
    }
    state["visuals"] = {
        title: min(x["start"] for x in script if x["section"] == title)
        for title in titles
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
    from itertools import accumulate

    timing = json.loads((out / "teaching.json").read_text())["timing"]
    starts = [tick / 10 for tick in accumulate(timing["lengths"][:-1], initial=0)]
    # The advert of the book stands between two chapters and is not a part of any.
    begins, more = advert.length(script)
    starts = [round(x + more, 1) if more and x >= begins else x for x in starts]
    state["qa"] = {
        "voices": info["speakers"] == ["orpheus", "luna", "zm_yunxi"],
        "review": bool(trace and trace[-1].startswith("reviewed by ")),
        "listening_present": any(
            x["section"] == hidden and x["hidden"] and x["pause"] >= 4
            for x in script
        ),
        "opening": True,
        "turns": state["subtitles"]["turns"] >= state["pedagogy"]["min_turns"],
        "timeline": state["editor"] == {"end": round(sum(timing["lengths"]) / 10 + more, 1), "starts": starts},
        "listening": all(
            x["hidden"]
            for x in script
            if x["section"] == hidden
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
