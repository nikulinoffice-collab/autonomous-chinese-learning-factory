"""Offline script-only acceptance. Never imports the render or delivery entry point."""

import json
from collections import Counter
from hashlib import sha256
from pathlib import Path

from .pathway import lesson_at, CATALOG
from .starter import WORDS


def preflight():
    """Fail closed before any network call or media job when assets drift."""
    base = Path(__file__).parent
    for name, digest in json.loads((base / "standard.json").read_text()).items():
        if sha256((base / name).read_bytes()).hexdigest() != digest:
            raise ValueError("production standard mismatch: " + name)
    if len(CATALOG) != 30:
        raise ValueError("course slots")
    return len(CATALOG)


def audit(n, blocks, u, *, paired=True):
    if len(blocks) != 12 or not all(blocks):
        raise ValueError("sections")
    closed = bool(u.plan and u.plan.get("closed"))
    from .lesson_v2 import rule_phrase
    from .tale import CUES, cue, told

    cues = tuple(map(cue, CUES)) if told(u.plan) else ()
    point = rule_phrase(u)
    lines = [x for b in blocks for x in b]
    counts = Counter(x.text for x in lines if x.phrase and x.echo != 1 and x.style != "key")
    if paired:
        for i, block in enumerate(blocks):
            for j, line in enumerate(block):
                if not line.echo and line.style != "slow":
                    continue
                if (
                    line.echo not in (1, 2)
                    or i not in (3, 4, 5, 7)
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
        for idx, targets in ((4, u.scenes[0]), (5, u.examples), (7, u.scenes[1])):
            if [x.phrase for x in blocks[idx] if x.echo == 2] != list(targets):
                raise ValueError("repetition coverage")
        taught = [x.phrase for x in blocks[3] if x.echo == 2]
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
            for x in blocks[3]:
                if x.echo == 2:
                    waiting.append(x.text)
                elif x.style == "context":
                    if x.phrase not in u.sentences or not all(
                        w in x.text for w in waiting
                    ):
                        raise ValueError("word without its sentence")
                    waiting = []
            if waiting:
                raise ValueError("word without its sentence")
    for x in lines:
        if x.phrase and (
            (x.phrase not in u.approved and not (x.style == "key" and x.phrase == point))
            or x.text != x.phrase.hanzi
            or len(x.text) != len(x.phrase.pinyin.split())
        ):
            raise ValueError("unapproved Mandarin")
    tale = told(u.plan)
    for section, scene in zip((1, 2) if tale else (1, 7), u.scenes, strict=True):
        dialogue = [x for x in blocks[section] if x.phrase and x.phrase not in cues][:4]
        if (
            tuple(x.phrase for x in dialogue) != scene
            or [x.speaker for x in dialogue] != (["orpheus"] * 4 if tale else ["orpheus", "luna"] * 2)
        ):
            raise ValueError("dialogue")
    if not {p.hanzi for p in u.approved} <= counts.keys():
        raise ValueError("missing phrase")
    standalone = max(counts.values())
    # Beginner lessons add one hearing of a sentence right after its new words.
    if standalone > (5 if closed else 4):
        raise ValueError(f"isolated repetition {n} {standalone}")
    words = {p.hanzi for p in u.words}
    if words != {x.text for x in blocks[3] if x.phrase and x.style != "context"}:
        raise ValueError("early teaching")
    if not tale and any(not x.hidden for x in blocks[6] if x.gap >= 4):
        raise ValueError("answer leak")
    turns = sum(x.gap >= 4 for x in lines)
    quiz = sum(x.gap >= 4 for x in blocks[9])
    chars = sum(
        len(text) for _, text in {(x.speaker, x.text) for x in lines if not x.phrase}
    )
    if not (
        len(words) in WORDS
        and len(u.examples) == 2
        and len(u.sentences) == 10
        and len(u.review) <= 7
        and quiz >= 4
    ):
        raise ValueError("density")
    if not {"orpheus", "luna"} == {x.speaker for x in lines if not x.phrase}:
        raise ValueError("voice profile")
    if turns < 20 or not 4 <= quiz <= 6 or chars > 3400:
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
        "echo_pairs": sum(x.echo == 2 for x in lines),
        "english_characters": chars,
        "review": [p.hanzi for p in u.review],
    }


def evidence(n, events, u, *, paired=True):
    from .lesson_v2 import TITLES
    from .timing import evidence as timing_evidence, free

    blocks = [[x for *_, j, x in events if i == j] for i in range(12)]
    result = audit(n, blocks, u, paired=paired)
    first = next(s for s, _, _, _, x in events if x.phrase)
    if first > 250:
        raise ValueError("first Mandarin")
    result.update(
        timing=timing_evidence(events, free(u.plan)),
        seconds=events[-1][2] / 10 if free(u.plan) else 600,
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
            (TITLES[i], x.text) for *_, i, x in events if x.phrase and p.hanzi in x.text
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
