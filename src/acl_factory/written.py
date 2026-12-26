"""Lessons that are ready: written by Claude and reviewed offline, lessons/*.json.

A lesson goes on to the voice only after its content and pronunciation pass the
local catalogue audit.  An owner ``read`` seal remains valid and is preserved.
"""

import json
from functools import lru_cache
from pathlib import Path

AUTHOR, READER = "claude", "owner"
READ = ("title", "talks", "grammar", "examples", "homework")  # what the owner reads
MORE = ("recall", "questions")  # and this, where a lesson has it


@lru_cache(1)
def lessons():
    """Every written lesson by its number on the map."""
    rows = [x for f in sorted((Path(__file__).parent / "lessons").glob("*.json")) for x in json.loads(f.read_text("utf8"))]
    out = {x["number"]: x for x in rows}
    if len(out) != len(rows):
        raise ValueError("written lesson twice")
    return out


def seal(lesson):
    """Stands in the file as "read" once the owner has read the lesson."""
    from .staged import digest

    return digest([lesson[k] for k in (*READ, *(k for k in (*MORE, "new") if k in lesson))])[:16]


def stop(job, why):
    # A person must act: read the lesson or change its text. No model may write another one instead.
    job.mark("script/" + why)
    raise ValueError(why.replace("_", " "))


def extra(lesson):
    """Sentences outside the two talks: old words in new sentences, questions about the story and their answers."""
    return [row for k in MORE for row in lesson.get(k, ())]


def method(lesson, plan):
    """What the plan of a written lesson adds, see tale.py."""
    out = {"method": 2} | {k: lesson[k] for k in (*MORE, "new") if k in lesson}
    return out | ({"tale": True} if "questions" in lesson else {})


def body_of(lesson, api):
    """The lesson in the form of the factory, and the pauses of its lines."""
    from . import agents, course_engine, draft, punctuation, starter

    rows = [row for talk in lesson["talks"] for row in talk]
    state = {"body": {}, "marks": {}}
    punctuation.keep(state, {"dialogs": rows, "examples": [*lesson["examples"], *extra(lesson)]})
    plain = lambda pairs: [[agents.normalize_hanzi(agents.join_clauses(z), 1, 40), e] for z, e in pairs]  # noqa: E731
    dialogs = plain(rows)
    if starter.recalls(api.course_plan):
        if why := draft.recollect(state, api, dialogs):
            raise ValueError(why)
        # A lesson of repetition from HSK 4 on brings a few new words too, and repeats fewer old ones with them.
        new = [list(x) for x in lesson.get("new", {}).items()]
        words = new + state["body"]["words"][: course_engine.RECALLED[0] - len(new) if new else None]
    else:
        words = [list(x) for x in lesson["words"].items()]
    return {
        "words": words, "dialogs": dialogs, "examples": plain(lesson["examples"]),
        "grammar": lesson["grammar"], "homework": lesson["homework"], "scene": lesson["title"],
    }, state["marks"]


def take(n, api, review):
    """The unit, its source and its trace, as staged.produce returns them. None when this lesson is not written yet."""
    from . import staged, tale
    from .memory import index

    job = api.job
    lesson = lessons().get(api.course_plan["step"] + 1)
    if not lesson:
        return None
    from .lesson_audit import review as audit_lesson

    audited = audit_lesson(lesson)
    owner_sealed = lesson.get("read") == seal(lesson)
    if not owner_sealed and not audited["approved"]:
        stop(job, "catalogue_audit")
    api.course_plan |= method(lesson, api.course_plan)
    body, marks = body_of(lesson, api)
    if lesson.get("recall"):
        review = tale.recalled(lesson["recall"], index(job.history), {z for z, _ in body["words"]})
    if (job.state.get("correction") or {}).get("prior") == body:
        stop(job, "written_lesson_length")  # the recorded voice did not fit, the same text would not fit again
    reviewer = READER if owner_sealed else "local-audit-v1"
    s = {
        "version": api.version, "schema16": 1, "attempt": 1, "body": body, "marks": marks,
        "owners": {k: [AUTHOR] for k in ("words", "dialogs", "grammar")},
        "fix": {}, "pending": {}, "fails": {}, "rejections": {},
        "stage": "CP08", "verdict": "PASS", "reviewer": reviewer, "route": reviewer, "source": AUTHOR,
        "audit": audited,
        "trace": ["written by " + AUTHOR], "done": [*body], "checkpoints": [f"CP0{k}" for k in range(1, 9)],
    }
    unit = staged.compose(n, s, api, review)
    if not job.call("checkpoint152", number=n, value={"data": s, "hash": staged.digest(s)}, event=None).get("saved"):
        raise ValueError("checkpoint refused")
    return unit, AUTHOR, [*s["trace"], "reviewed by " + reviewer]
