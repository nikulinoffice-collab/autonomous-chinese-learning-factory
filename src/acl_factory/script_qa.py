"""Offline script-only acceptance. Never imports the render or delivery entry point."""

import json
from collections import Counter
from hashlib import sha256
from pathlib import Path

from .pathway import lesson_at, CATALOG
from .starter import WORDS


def preflight(*, catalogue=True):
    """Fail closed before any network call or media job when assets drift."""
    base = Path(__file__).parent
    for name, digest in json.loads((base / "standard.json").read_text()).items():
        if sha256((base / name).read_bytes()).hexdigest() != digest:
            raise ValueError("production standard mismatch: " + name)
    if len(CATALOG) != 30:
        raise ValueError("course slots")
    if not catalogue:  # Docker checks the full edition. Runtime checks the actual row in written.take.
        return len(CATALOG)
    from .lesson_audit import catalogue_report

    report = catalogue_report()
    if report["lessons"] != 1750 or not report["approved"]:
        raise ValueError("lesson catalogue audit")
    return len(CATALOG)


def ordered(blocks, u, layout, cues):
    """One talk is finished before the other begins, so that nothing is mixed in the head of the learner."""
    from .order import goals, keys
    from .steps import STYLES
    from .tale import told

    def said(i):
        # A word recalled after the last echo is not an extra dialogue line.
        result = set()
        for j, x in enumerate(blocks[i]):
            if not x.phrase or x.phrase in cues or x.style in STYLES:
                continue
            if (i in layout.repeat[:2] and x.phrase in u.new and x.phrase not in u.sentences
                    and j and blocks[i][j-1].style == "question" and not x.echo):
                continue
            result.add(x.phrase)
        return result
    one, two = map(set, u.scenes)
    if [x.text.split(", ", 1)[1].lower() for x in blocks[0] if x.style == "plan"] != [g.lower() + "." for g in goals(u)]:
        raise ValueError("lesson without a plan")
    if [x.phrase for x in blocks[layout.keys] if x.phrase] != list(keys(u)):
        raise ValueError("lesson without a summary")
    if told(u.plan):
        if not one | two <= said(1) & said(5) or said(3) != one or said(4) != two:
            raise ValueError("story out of order")
        return
    if any(said(i) & two for i in range(5)) or any(said(i) & one for i in range(5, 8)):
        raise ValueError("talks are mixed")
    if any(said(i) != talk for i, talk in ((1, one), (3, one), (4, one), (5, two), (7, two), (9, two))):
        raise ValueError("talk out of order")
    if not one | two >= {*keys(u)}:
        raise ValueError("lesson without a summary")


def audit(n, blocks, u, *, paired=True):
    if len(blocks) != 12 or not all(blocks):
        raise ValueError("sections")
    closed = bool(u.plan and u.plan.get("closed"))
    from . import order, steps
    from .lesson_v2 import rule_phrase
    from .tale import told

    layout = order.of(u.plan)
    cues = order.cues(u) if layout else ()
    words_in = layout.words if layout else (3,)
    pairs_in = layout.repeat + layout.words if layout else (3, 4, 5, 7)
    memory = layout.memory if layout else 9
    point = rule_phrase(u)
    lines = [x for b in blocks for x in b]
    counts = Counter(x.text for x in lines if x.phrase and x.echo != 1 and x.style not in ("key", *steps.STYLES))
    # A light word such as 呢 is taught inside a short piece.
    inside = lambda x: x.style == "step" and x.of in u.new  # noqa: E731
    counts.update(x.of.hanzi for x in lines if inside(x))
    if paired:
        for i, block in enumerate(blocks):
            for j, line in enumerate(block):
                if not line.echo and line.style != "slow":
                    continue
                if (
                    line.echo not in (1, 2)
                    or i not in pairs_in
                    or not line.phrase
                    or line.hidden
                ):
                    raise ValueError("repetition placement")
                start = j if line.echo == 1 else j - 1
                if start < 0 or start + 1 >= len(block):
                    raise ValueError("repetition incomplete")
                a, b = block[start : start + 2]
                if (
                    (a.echo, b.echo, a.style, b.style) != (1, 2, "model", "slow")
                    or a.phrase != b.phrase
                    or not 0.4 <= a.gap <= 1.2
                    or b.gap < 4
                ):
                    raise ValueError("repetition pair")
        first, second, rule = layout.repeat if layout else (4, 7, 5)
        for idx, targets in ((first, u.scenes[0]), (rule, u.examples), (second, u.scenes[1])):
            if [x.phrase for x in blocks[idx] if x.echo == 2] != list(targets):
                raise ValueError("repetition coverage")
        vocabulary = [x for i in words_in for x in blocks[i]]
        taught = [x.of if inside(x) else x.phrase for x in vocabulary if x.echo == 2 or inside(x)]
        if u.new and (
            sorted(taught, key=lambda p: p.hanzi)
            != sorted(u.new, key=lambda p: p.hanzi)
            if closed
            else taught != list(u.new)
        ):
            raise ValueError("repetition vocabulary")
        if closed and u.new:
            # Every new word is explained alone, then heard in the next full sentence.
            waiting = []
            for x in vocabulary:
                if x.echo == 2 or inside(x):
                    waiting.append(x.of.hanzi if inside(x) else x.text)
                elif x.style == "context":
                    if x.phrase not in u.sentences or not all(
                        w in x.text for w in waiting
                    ):
                        raise ValueError("word without its sentence")
                    waiting = []
            if waiting:
                raise ValueError("word without its sentence")
    for x in lines:
        if x.style in steps.STYLES:
            if not steps.belongs(x.phrase, u.approved) or x.text != x.phrase.hanzi or len(x.text) != len(x.phrase.pinyin.split()):
                raise ValueError("unapproved Mandarin")
        elif x.phrase and (
            (x.phrase not in (*u.approved, *cues) and not (x.style == "key" and x.phrase == point))
            or x.text != x.phrase.hanzi
            or len(x.text) != len(x.phrase.pinyin.split())
        ):
            raise ValueError("unapproved Mandarin")
    tale = told(u.plan)
    for k, (section, scene) in enumerate(zip(layout.talks if layout else (1, 7), u.scenes, strict=True)):
        heard = [x for x in blocks[section] if x.phrase and x.phrase not in cues]
        dialogue = heard[4 * k :][:4] if tale else heard[:4]
        if (
            tuple(x.phrase for x in dialogue) != scene
            or [x.speaker for x in dialogue] not in ([["orpheus"] * 4] if tale else [["orpheus", "luna"] * 2, *([["luna", "orpheus"] * 2] if layout else [])])
        ):
            raise ValueError("dialogue")
    if not {p.hanzi for p in u.approved} <= counts.keys():
        raise ValueError("missing phrase")
    standalone = max(counts.values())
    # Beginner lessons add one hearing of a sentence right after its new words.
    if standalone > (9 if layout else 5 if closed else 4):
        raise ValueError(f"isolated repetition {n} {standalone}")
    words = {p.hanzi for p in u.words}
    if words != {x.of.hanzi if inside(x) else x.text for i in words_in for x in blocks[i] if x.phrase and (inside(x) or x.style not in ("context", *steps.STYLES))}:
        raise ValueError("early teaching")
    if any(not x.hidden for x in blocks[6] if x.gap >= 4) if not layout else any(x.phrase and not x.hidden for x in blocks[memory] if x.gap >= 4):
        raise ValueError("answer leak")
    if layout:
        ordered(blocks, u, layout, cues)
    turns = sum(x.gap >= 4 for x in lines)
    quiz = sum(x.gap >= 4 for x in blocks[memory])
    chars = sum(
        len(text) for _, text in {(x.speaker, x.text) for x in lines if not x.phrase}
    )
    if not (
        len(words) in WORDS
        and len(u.examples) == 2
        and len(u.sentences) == 10
        and len(u.review) <= 7
        and quiz >= (2 if tale else 4)
    ):
        raise ValueError("density")
    if not {"orpheus", "luna"} == {x.speaker for x in lines if not x.phrase}:
        raise ValueError("voice profile")
    if turns < 20 or not layout and quiz > 6 or chars > 3400:
        raise ValueError("practice or speech budget")
    return {
        "lesson": n,
        "topic": u.scene if u.plan else lesson_at(n).topic,
        "words": len(words),
        "examples": len(u.sentences),
        "dialogues": 2,
        "quiz": quiz,
        "turns": turns,
        "isolated_max": standalone,
        # The database wants ten sentences and every new word here. A light word is heard twice too, inside its short piece.
        "echo_pairs": sum(x.echo == 2 or inside(x) for x in lines),
        "english_characters": chars,
        "review": [p.hanzi for p in u.review],
    }


def dense(report):
    """The same limits before the render and in the finished archive. A written lesson opens with its plan,
    and its length decides how many answers it asks from memory."""
    from .order import of

    if of(report.get("course")):
        return report["quiz"] >= 2 and report["first_mandarin"] <= 45
    return 4 <= report["quiz"] <= 6 and report["first_mandarin"] <= 25


def evidence(n, events, u, *, paired=True):
    from . import order
    from .lesson_v2 import TITLES
    from .timing import evidence as timing_evidence

    layout = order.of(u.plan)
    titles = layout.titles if layout else TITLES

    blocks = [[x for *_, j, x in events if i == j] for i in range(12)]
    result = audit(n, blocks, u, paired=paired)
    first = next(s for s, _, _, _, x in events if x.phrase)
    if first > (450 if layout else 250):  # the plan of the lesson comes first
        raise ValueError("first Mandarin")
    result.update(
        timing=timing_evidence(events, bool(layout)),
        seconds=events[-1][2] / 10 if layout else 600,
        first_mandarin=first / 10,
        grammar=u.rule,
        turns=sum(e - t >= 40 for _, t, e, _, _ in events),
    )
    if result["turns"] < 20 or any(
        x.gap >= 4 and e - stop < 40 for _, stop, e, _, x in events
    ):
        raise ValueError("practice timing")
    result["spoken_counts"] = dict(Counter(x.text for *_, x in events if x.phrase))
    result["introduced"] = [[p.hanzi, p.pinyin, p.gloss] for p in u.new]
    if u.plan:
        from .course_engine import evidence as course_evidence

        result["course"] = course_evidence(u, u.plan)
        fresh = {p.hanzi for p in u.new}
        result["active"] = [p.hanzi for p in u.review] + [z for z in u.plan["focus"] if z not in fresh]
        if u.plan["kind"] != "learn":
            result["targets"] = [[p.hanzi, p.pinyin, p.gloss] for p in u.words]
    else:
        result["active"] = [p.hanzi for p in u.review[:2] + u.review[3:5]]
    from .recovery import current
    from .memory import index

    job = current.get()
    result["contextual"] = (
        [z for z in index(job.history) if any(z in p.hanzi for p in u.sentences)]
        if job
        else []
    )
    from .course_engine import INTERVALS

    prior = index(job.history) if job else {}
    result["usage"] = {}
    for p in u.words + u.review:
        uses = [
            (titles[i], x.text) for *_, i, x in events if x.phrase and p.hanzi in x.text
        ]
        result["usage"][p.hanzi] = {
            "pinyin": p.pinyin,
            "meaning": p.gloss,
            "contexts": uses,
            "occurrences": len(uses),
            # Only the next due date is known until another active attempt occurs.
            "review_slots": [
                n
                + INTERVALS[
                    min(
                        7,
                        len(prior.get(p.hanzi, {}).get("active", []))
                        + int(p.hanzi in result["active"]),
                    )
                ]
            ]
            if p.hanzi in result["active"] or p in u.words
            else [],
        }
    return result


def main():
    print(
        json.dumps({"slots": preflight(), "mode": "configuration only", "generated": 0})
    )


if __name__ == "__main__":
    main()
