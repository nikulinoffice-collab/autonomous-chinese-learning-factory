"""Offline script-only acceptance. Never imports the render or delivery entry point."""

import json
from collections import Counter
from hashlib import sha256
from pathlib import Path

from .studio import course

LESSONS = course()


def preflight():
    """Fail closed before any network call or media job when assets drift."""
    base = Path(__file__).parent
    for name, digest in json.loads((base / "standard.json").read_text()).items():
        if sha256((base / name).read_bytes()).hexdigest() != digest:
            raise ValueError("production standard mismatch: " + name)
    if len(LESSONS) != 30:
        raise ValueError("course slots")
    return len(LESSONS)


def audit(n, blocks, u):
    if len(blocks) != 12 or not all(blocks):
        raise ValueError("sections")
    lines = [x for b in blocks for x in b]
    spoken = [x.text for x in lines if x.phrase]
    counts = Counter(spoken)
    for x in lines:
        if x.phrase and (
            x.phrase not in u.approved
            or x.text != x.phrase.hanzi
            or len(x.text) != len(x.phrase.pinyin.split())
        ):
            raise ValueError("unapproved Mandarin")
    for section, scene in zip((1, 7), u.scenes, strict=True):
        dialogue = [x for x in blocks[section] if x.phrase][:4]
        if (
            tuple(x.phrase for x in dialogue) != scene
            or [x.speaker for x in dialogue] != ["orpheus", "luna"] * 2
        ):
            raise ValueError("dialogue")
    if not {p.hanzi for p in u.approved} <= counts.keys():
        raise ValueError("missing phrase")
    standalone = max(counts.values())
    if standalone > 4:
        raise ValueError(f"isolated repetition {n} {standalone}")
    words = {p.hanzi for p in u.words}
    if words != {x.text for x in blocks[3] if x.phrase}:
        raise ValueError("early teaching")
    if any(not x.hidden for x in blocks[6] if x.gap >= 4):
        raise ValueError("answer leak")
    turns = sum(x.gap >= 4 for x in lines)
    quiz = sum(x.gap >= 4 for x in blocks[9])
    chars = sum(
        len(text) for _, text in {(x.speaker, x.text) for x in lines if not x.phrase}
    )
    if not (
        6 <= len(words) <= 8
        and len(u.examples) == 2
        and len(u.sentences) == 10
        and len(u.review) <= 5
        and quiz >= 4
    ):
        raise ValueError("density")
    if not {"orpheus", "luna"} == {x.speaker for x in lines if not x.phrase}:
        raise ValueError("voice profile")
    if turns < 20 or not 4 <= quiz <= 6 or chars > 3400:
        raise ValueError("practice or speech budget")
    return {
        "lesson": n,
        "topic": LESSONS[n - 1].topic,
        "words": len(words),
        "examples": len(u.sentences),
        "dialogues": 2,
        "quiz": quiz,
        "turns": turns,
        "isolated_max": standalone,
        "english_characters": chars,
        "review": [p.hanzi for p in u.review],
    }


def evidence(n, events, u):
    from .lesson_v2 import ENDS, TITLES

    blocks = [[x for *_, j, x in events if i == j] for i in range(12)]
    result = audit(n, blocks, u)
    first = next(s for s, _, _, _, x in events if x.phrase)
    if first > 250 or [
        max(e for _, _, e, j, _ in events if i == j) for i in range(12)
    ] != [t * 10 for t in ENDS]:
        raise ValueError("timing")
    result.update(
        seconds=600,
        first_mandarin=first / 10,
        grammar=blocks[5][0].text,
        turns=sum(e - t >= 40 for _, t, e, _, _ in events),
    )
    if result["turns"] < 20 or any(
        x.gap >= 4 and e - stop < 40 for _, stop, e, _, x in events
    ):
        raise ValueError("practice timing")
    result["spoken_counts"] = dict(Counter(x.text for *_, x in events if x.phrase))
    result["introduced"] = [[p.hanzi, p.pinyin, p.gloss] for p in u.words]
    result["active"] = [p.hanzi for p in u.review[:2] + u.review[3:5]]
    from .recovery import current
    from .memory import index

    job = current.get()
    result["contextual"] = (
        [z for z in index(job.history) if any(z in p.hanzi for p in u.sentences)]
        if job
        else []
    )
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
            "review_slots": [n + d for d in (1, 3, 7, 14, 28) if n + d <= 30]
            if p in u.words
            else [],
        }
    return result


def main():
    print(
        json.dumps({"slots": preflight(), "mode": "configuration only", "generated": 0})
    )


if __name__ == "__main__":
    main()
