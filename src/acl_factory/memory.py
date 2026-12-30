"""Rebuild exposure counts from verified evidence. No prospective content."""

import json
from hashlib import sha256
from pathlib import Path

from . import course_map
from .agents import OFFSETS, generate, parse, reading, today
from .curriculum import Phrase
from .gateway import Budget
from .lesson_budget import lesson_ledger


def index(history):
    result = {}
    for i, item in enumerate(history, 1):
        row = item["record"]
        for z, py, g in row["introduced"]:
            result.setdefault(
                z, {"phrase": Phrase(z, today(z, py), g), "first": i, "active": [], "seen": []}
            )
        for z in course_map.pieces(row.get("course", {}).get("rule")):
            # A grammar lesson leaves its words behind. They are known, but they are no vocabulary to repeat.
            result.setdefault(
                z, {"phrase": Phrase(z, reading(z), "word of a rule"), "first": i, "active": [], "seen": [], "form": True}
            )
        for z in set(row["review"] + row.get("contextual", [])):
            if z in result:
                result[z]["seen"].append(i)
        for z in row["active"]:
            if z in result:
                result[z]["active"].append(i)
    return result


def select(n, mem):
    def rank(r):
        due = r["first"] + OFFSETS[min(len(r["active"]), len(OFFSETS) - 1)]
        return (due > n, len(r["active"]), len(r["seen"]), due, r["phrase"].hanzi)

    ranked = sorted(mem.values(), key=rank)
    # Reserve one active slot for a recent item and one for a longer interval.
    picks = []
    for group in (
        [r for r in ranked if r["first"] == n - 1],
        [r for r in ranked if r["active"] and not rank(r)[0]],
        ranked,
    ):
        for r in group:
            if r not in picks:
                picks.append(r)
            if group is not ranked or len(picks) >= 5:
                break
    if len(picks) == 5:
        picks.insert(2, picks.pop())
    return tuple(r["phrase"] for r in picks)


def payload(u):
    def rows(values):
        return [[p.hanzi, p.gloss] for p in values]

    return {
        "words": rows(u.words),
        "dialogs": rows(u.sentences[:8]),
        "examples": rows(u.examples),
        "grammar": u.rule,
        "scene": u.scene,
        "homework": u.task,
    }


def binding(n, history, plan, body, trace, source, extra=None):
    # Change these versions when educational or validation semantics change.
    contract = {"schema": 1, "curriculum": 152, "validation": 1}
    return sha256(
        json.dumps(
            [contract, n, [x["sha"] for x in history], plan, body, trace, source]
            + ([extra] if extra else []),
            sort_keys=True,
            allow_nan=False,
        ).encode()
    ).hexdigest()


def sealed(draft):
    return {k: draft[k] for k in ("review", "marks") if k in draft}


def reviewed_checkpoint(state, d):
    from .staged import digest

    cp = (state.get("work152") or [None])[0] or {}
    data = cp.get("data") or {}
    owners = data.get("owners", {})
    return (
        cp.get("hash") == digest(data)
        and data.get("stage") == "CP08"
        and data.get("verdict") == "PASS"
        and data.get("body") == d["body"]
        and data.get("version") == d["version"]
        and data.get("reviewer")
        and owners.keys() >= {"words", "dialogs", "grammar"}
        and all(data["reviewer"] not in names for names in owners.values())
    )


def unproven(job, d):
    """The yes of a reviewer that approves everything says nothing, see free_routes.WEAK_REVIEWERS."""
    from .agents import identity
    from .free_routes import weak_reviewer, weakly_approved

    data = ((job.state.get("work152") or [None])[0] or {}).get("data") or {}
    # The trace of the free router names no model, the working copy does.
    return weak_reviewer(identity(d["trace"][-1].removeprefix("reviewed by "))) or (
        data.get("body") == d["body"] and weakly_approved(data)
    )


def withdraw(job):
    """Take the approval back. The text stays in the working copy and gets a real reviewer."""
    attempt = (job.state.get("correction") or {}).get("attempt", 0)
    if attempt >= 2:
        job.stage = "timing_hold"  # the database allows no third correction, a person must look
        raise ValueError("weak review")
    # The database keeps a draft from being changed. This request is the one that gives it back,
    # and timing.rewrites() knows that such an issue asks for no edit of a line.
    issue = "section overflow 0 -1"
    job.call("timing", issue=issue)
    job.state.update(draft=None, correction={"issue": issue, "attempt": attempt + 1})


def approved(job):
    n = job.n
    mem = index(job.history)
    from .course_engine import known, prepare

    plan, review = prepare(job.history, mem)
    plan["policy"] = 152
    # Pin approvals to validated inputs, policy and the media standard.
    root = Path(__file__).parent
    version = sha256(
        json.dumps(
            [
                n,
                plan,
                [[p.hanzi, p.pinyin, p.gloss] for p in review],
                [x["sha"] for x in job.history],
            ]
        ).encode()
        + b"".join(
            (root / file).read_bytes()
            for file in (
                "agents.py",
                "repair.py",
                "staged.py",
                "script_state.py",
                "dialogue_generation.py",
                "draft.py",
                "talk.py",
                "variants.py",
                "simplified.json",
                "section_repair.py",
                "script_review.py",
                "story.py",
                "starter.py",
                "grammar_lab.py",
                "free_routes.py",
                "model_routing.py",
                "gateway.py",
                "course_engine.py",
                "course_map.py",
                "course_map.txt",
                "hsk.py",
                "hsk.txt",
                "official.json",
                "lesson_v2.py",
                "standard.json",
                "neutral.json",
                "second.json",
                "readings.py",
                "punctuation.py",
                "script_qa.py",
                "memory.py",
                "written.py",
                "lesson_audit.py",
                "catalogue_lock.py",
                "tale.py", "order.py", "steps.py",
            )
        )
    ).hexdigest()
    from . import written
    from types import SimpleNamespace

    fixed = written.protected(n) or written.protected(plan["step"] + 1)
    d = job.state["draft"]
    if fixed:
        # Construct only from the locked source. Even recovery needs no model credentials.
        local = SimpleNamespace(job=job, version=version, history=known(mem, plan),
                                course_plan=plan, verified=job.history, correction=None)
        result = written.take(n, local, review, save=not d)
        if not result:
            written.stop(job, "catalogue_missing")
        u, source, trace = result
        if d and (d.get("source") != source or d.get("body") != payload(u)
                  or d.get("plan") != json.loads(json.dumps(u.plan)) or d.get("marks", {}) != {
                      p.hanzi: p.author for p in u.sentences + u.recall + u.questions if p.author}
                  or d.get("review") != [[p.hanzi, p.pinyin, p.gloss] for p in u.review]):
            written.stop(job, "catalogue_draft")
    if d:
        # The approval binds its own plan. A newer version may plan this lesson differently,
        # the approved one is still finished as it was reviewed.
        bound = "binding17" in d and d["plan"].get("policy") == 152
        valid = (
            d["binding17"]
            == binding(n, job.history, d["plan"], d["body"], d["trace"], d["source"], sealed(d))
            if bound
            else d["version"] == version or reviewed_checkpoint(job.state, d)
        )
        if (
            not valid
            or not bound
            and d["plan"] != plan
            or not d["trace"]
            or not d["trace"][-1].startswith("reviewed by ")
        ):
            if fixed:
                written.stop(job, "catalogue_draft")
            raise ValueError("stale approval")
        if fixed:
            return u, source, d["trace"]
        if not unproven(job, d):
            if "review" in d:
                review = tuple(Phrase(*x) for x in d["review"])
            return parse(json.dumps(d["body"]), review, d["plan"], d.get("marks")), d["source"], d["trace"]
        withdraw(job)
    if not fixed:
        api = Budget(ledger=lesson_ledger())
        api.job = job
        api.version = version
        api.history = known(mem, plan)
        api.course_plan = plan
        api.verified = job.history
        api.resources = job.state.get("resources")
        from .timing import rewrites

        # A length no single edit can fix: write a new lesson instead of repeating the old one.
        api.correction = job.state.get("correction")
        if api.correction and rewrites(api.correction["issue"]):
            api.correction = None
        u, source, trace = generate(n, api, review)
    plan = u.plan or plan  # with the words that the talks of a repetition brought back
    value = {
        "version": version,
        "plan": plan,
        "body": payload(u),
        "source": source,
        "trace": trace,
        # What the lesson was reviewed with. A later version may choose other words to repeat.
        "review": [[p.hanzi, p.pinyin, p.gloss] for p in u.review],
        "marks": {p.hanzi: p.author for p in u.sentences + u.recall + u.questions if p.author},
    }
    value["binding17"] = binding(n, job.history, plan, value["body"], trace, source, sealed(value))
    job.call("approve", value=value)
    # The archive is compared with the plan and the old words that were approved, in this run too and not only after a restart.
    job.state["draft"] = value
    return u, source, trace
