"""Deterministic review of the written lesson catalogue.

This module is deliberately offline.  It checks the complete lesson source
before a written lesson can enter the media pipeline.  It does not invent or
rewrite teaching content and it never calls an external model.
"""

import json
import re
from collections import Counter
from functools import lru_cache
from pathlib import Path

from . import hsk, readings

from .catalogue_lock import SHA256, fingerprint

AUDIT_VERSION = "lesson-audit-2"
_HAN = re.compile("[一-鿿]+")
_QUESTION = re.compile(r"[?？](?:[\"”’']\s*)?$")
_CONTEXT = (
    (re.compile(r"(?<=[一二三四五六七八九十几那这])行(?=[字小脚])"), "háng"),
    (re.compile(r"(?<![这那哪一二两几])种(?=(?:了|菜|树|地|花|粮|米|玉米|西红柿|蔬菜))"), "zhòng"),
    (re.compile(r"(?<!公)教(?=(?:他|她|汤姆|你|我|孩子|大家|人))"), "jiāo"),
    (re.compile(r"还(?=(?:回来|回去|钱|书|债|贷款|清))"), "huán"),
)


def _pairs(lesson):
    for key in ("talks", "examples", "recall", "questions"):
        if key == "talks":
            rows = [row for talk in lesson.get(key, ()) for row in talk]
        else:
            rows = lesson.get(key, ())
        for index, row in enumerate(rows):
            if isinstance(row, list) and len(row) == 2:
                yield key + f"[{index}]", row[0], row[1]


def _clean(text):
    return "".join(_HAN.findall(text or ""))


def _reading_errors(text):
    plain = _clean(text)
    if not plain:
        return []
    sounds = readings.read(plain)
    errors = []
    for pattern, expected in _CONTEXT:
        for match in pattern.finditer(plain):
            at = match.start()
            if sounds[at] != expected:
                errors.append({"character": plain[at], "actual": sounds[at], "expected": expected})
    return errors


def catalogue():
    rows = []
    for path in sorted((Path(__file__).parent / "lessons").glob("*.json")):
        rows.extend(json.loads(path.read_text("utf8")))
    return rows


@lru_cache(1)
def catalogue_report():
    return _inspect(catalogue(), full=True)


def _inspect(rows, full=False):
    numbers = [x.get("number") for x in rows]
    titles = [x.get("title") for x in rows]
    issues = []
    if full and numbers != list(range(1, 1751)):
        issues.append({"kind": "catalogue", "message": "lesson numbers are not contiguous"})
    if len(set(titles)) != len(titles):
        issues.append({"kind": "catalogue", "message": "duplicate lesson title"})
    for lesson in rows:
        n = lesson.get("number")
        if type(n) is not int or not 1 <= n <= 1750 or fingerprint(lesson) != SHA256[n-1]:
            issues.append({"lesson": n, "kind": "integrity", "message": "lesson differs from locked edition"})
            continue
        if not isinstance(n, int) or not lesson.get("title") or not lesson.get("grammar") or not lesson.get("homework"):
            issues.append({"lesson": n, "kind": "structure", "message": "missing title, grammar or homework"})
        if [len(x) for x in lesson.get("talks", ())] != [4, 4]:
            issues.append({"lesson": n, "kind": "structure", "message": "each talk must contain four pairs"})
        for field, chinese, english in _pairs(lesson):
            if not isinstance(chinese, str) or not _clean(chinese) or not isinstance(english, str) or not english.strip():
                issues.append({"lesson": n, "field": field, "kind": "structure", "message": "empty bilingual pair"})
            if bool(_QUESTION.search(chinese)) != bool(_QUESTION.search(english)):
                issues.append({"lesson": n, "field": field, "kind": "punctuation", "message": "question punctuation differs"})
            for error in _reading_errors(chinese):
                issues.append({"lesson": n, "field": field, "kind": "reading", **error})
    gaps = hsk.missing(rows) if full and not issues else []
    return {
        "version": AUDIT_VERSION,
        "lessons": len(rows),
        "pairs": sum(1 for lesson in rows for _ in _pairs(lesson)),
        "issues": issues,
        "issue_counts": dict(Counter(x["kind"] for x in issues)),
        "hsk_gaps": [{"word": word, "level": level} for word, level in gaps],
        "approved": not issues,
    }


def review(lesson):
    """Return the lesson-specific result used by the autonomous writer."""
    report = _inspect([lesson])
    n = lesson.get("number")
    local = [x for x in report["issues"] if x.get("lesson") == n]
    return {
        "version": AUDIT_VERSION,
        "lesson": n,
        "approved": report["approved"],
        "issues": local,
    }


if __name__ == "__main__":
    print(json.dumps(catalogue_report(), ensure_ascii=False, indent=2))
    raise SystemExit(0 if catalogue_report()["approved"] else 1)
