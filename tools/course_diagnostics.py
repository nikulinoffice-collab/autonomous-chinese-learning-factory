"""Read-only course diagnostics. PYTHONPATH=src python tools/course_diagnostics.py > report.json"""
import json
import re
from collections import Counter, defaultdict
from statistics import mean
from xml.etree import ElementTree

from acl_factory import agents, art, course_map, google_voice, hsk, lesson_audit
from acl_factory import order, punctuation, readings, tones
from acl_factory.curriculum import Phrase


def inspect_line(raw, gloss, word=False, context=()):
    z = punctuation.bare(raw)
    author = "" if word else punctuation.authored(raw) or ""
    text = punctuation.marked(z, gloss, author)
    py = (readings.heard(z, context) if word else None) or punctuation.voiced(text, agents.reading(z))
    phrase = Phrase(z, py, gloss, author)
    xml = ElementTree.fromstring(google_voice.ssml(py, z, text))
    sent = [int(s[-1]) for part in xml for s in part.attrib["ph"].split()]
    visible = art.heard(phrase, py.split())
    issues = []
    if "".join(part.text for part in xml) != z or len(sent) != len(z) or sent != visible:
        issues.append("screen_voice")
    start = 0
    for part, _ in punctuation.clauses(text):
        said = py.split()[start:start + len(part)]
        actual = sent[start:start + len(part)]
        base = [tones.tone(s) for s in said]
        for i, t in enumerate(base):
            if (t == 3 and base[i+1:i+2] == [3] and actual[i] != 2
                    and base[i+2:i+3] != [3] and (not i or base[i-1] != 3)):
                issues.append("third_pair")
            if part[i] == "不" and said[i] == "bù" and base[i+1:i+2] == [4] and actual[i] != 2:
                issues.append("bu")
            if t == 0 and actual[i] != 0:
                issues.append("neutral")
        if "333" in "".join(map(str, base)):
            issues.append("third_group")
        if not word and len(punctuation.clauses(text)) > 1 and said != readings.read(part):
            issues.append("clause_context")
        start += len(part)
    return py, sent, sorted(set(issues))


def level_summary(rows):
    return dict(first=rows[0]["n"], last=rows[-1]["n"],
                mean_length=round(mean(r["length"] for r in rows), 2),
                new=round(mean(r["new"] for r in rows), 2),
                recall=round(mean(r["recall"] for r in rows), 2),
                pace=rows[0]["pace"], slow=rows[0]["slow"])


def report():
    audit = lesson_audit.catalogue_report()
    if not audit["approved"]:
        raise ValueError("Check catalogue lock before running diagnostics")
    taught, found, segmented = (defaultdict(set) for _ in range(3))
    evidence = {}
    rows, flags, counts = [], [], Counter()
    for lesson in lesson_audit.catalogue():
        n = lesson["number"]
        lv = course_map.weeks()[(n-1)//7]["level"]
        vocabulary = {**lesson.get("words", {}), **lesson.get("new", {})}
        lines = list(lesson_audit._pairs(lesson))
        context = [punctuation.bare(z) for _, z, _ in lines[:10]]
        lengths = [len(z) for z in context[:8]]
        pace, slow, rest = order.training(lv, n)
        rows.append(dict(n=n, level=lv, length=mean(lengths), longest=max(lengths),
                         new=len(vocabulary), recall=len(lesson.get("recall", [])),
                         story="questions" in lesson, pace=pace, slow=slow, extra_rest=rest))
        for z, en in vocabulary.items():
            taught[z].add(n)
            lines.append(("word", z, en))
        for field, raw, en in lines:
            if field != "word":
                for w in hsk.occurrences(raw):
                    found[w].add(n)
                for part in re.findall("[一-鿿]+", raw):
                    for w in readings.cut(part):
                        segmented[w].add(n)
                    for w in set(hsk.occurrences(part)):
                        if w not in evidence:
                            evidence[w] = (n, " / ".join(readings.cut(part)))
            py, sent, issues = inspect_line(raw, en, field == "word", context)
            counts["entries"] += 1
            counts["syllables"] += len(sent)
            counts.update("tone"+str(t) for t in sent)
            counts.update(issues)
            for issue in issues:
                flags.append([n, field, raw, py, "".join(map(str, sent)), issue])
    words = []
    levels = {}
    for lv in range(1, 7):
        group = [r for r in rows if r["level"] == lv]
        levels[lv] = level_summary(group)
        for w, rank in sorted(hsk.table().items()):
            if rank != lv:
                continue
            first = min(taught[w], default=None)
            later = [n for n in segmented[w] if first and n > first]
            variant = w[:-1] if w.endswith("儿") else ""
            variant_at = min(taught[variant] | segmented[variant], default=None) if variant else None
            words.append(dict(example=evidence.get(w), variant_at=variant_at, level=lv, word=w, taught=first, seen=min(found[w], default=None),
                              token=min(segmented[w], default=None), repeats=len(later),
                              last=max(later, default=None)))
    edges = [dict(level=lv, before=level_summary(rows[i-7:i]), after=level_summary(rows[i:i+7]))
             for lv in range(2, 7) for i in [levels[lv]["first"]-1]]
    return dict(counts=counts, flags=flags, lessons=rows, words=words, levels=levels, edges=edges)


if __name__ == "__main__":
    print(json.dumps(report(), ensure_ascii=False))
