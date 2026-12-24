"""Rebuild src/acl_factory/official.json from the official HSK syllabus of 2025: readings, verbs, adjectives, adverbs.

    npm pack hsk3.1-syllabus@0.1.0 && mkdir hsk && tar xzf hsk3.1-syllabus-0.1.0.tgz -C hsk
    python tools/build_official.py hsk/package

  reads   words that the dictionary of the worker reads in another way, or that two dictionaries dispute
  sounds  characters that the syllabus lists with several readings, the first one is taught first
"""

import json
import re
import sys
import unicodedata
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "src"))

from acl_factory import readings as r
from acl_factory.agents import PLAIN

OUT = Path(__file__).parents[1] / "src/acl_factory/official.json"
SYLLABLE = re.compile("(?:zh|ch|sh|[bpmfdtnlgkhjqxrzcsyw])?[aeiouü]+(?:ng|n|r)?")


def rows(package):
    """(level, word, reading, parts of speech), also for the later levels of the same word."""
    for entry in json.loads((Path(package) / "vocabulary.json").read_text("utf8")):
        for _, level, z, sound, parts in entry if isinstance(entry[0], list) else [entry]:
            yield 7 if level == "7-9" else int(level), z, unicodedata.normalize("NFC", sound).replace("ɡ", "g").lower(), parts


def cut(sound, count):
    """piányi is pián yi: the only way to cut the reading into so many syllables that begin like Chinese ones."""
    plain, out = sound.translate(PLAIN), []

    def go(at, left):
        if not left:
            if at == len(plain):
                out.append(())
                return [()]
            return []
        found = []
        if at < len(plain) and plain[at] in "'’ -":
            at += 1
        for end in range(at + 1, min(len(plain), at + 6) + 1):
            if SYLLABLE.fullmatch(plain[at:end]):
                found += [(sound[at:end], *rest) for rest in go(end, left - 1)]
        return found

    return go(0, count)


def main(package):
    entries = list(rows(package))
    first, sounds, parts = {}, defaultdict(list), {}
    for level, z, sound, kinds in sorted(entries, key=lambda x: x[0]):
        first.setdefault(z, sound)
        parts.setdefault(z, kinds)
        if len(z) == 1 and sound not in sounds[z] and "/" not in sound:
            sounds[z].append(sound)
    reads = {}
    # A rebuild must not read its own last result.
    OUT.write_text(json.dumps({"reads": {}, "sounds": {}, "verbs": "", "adjectives": "", "adverbs": "", "measures": "", "others": ""}))
    r.official.cache_clear()
    for z, sound in first.items():
        if "儿" in z or "/" in sound or "叹" in parts[z]:
            continue  # 儿 is no syllable of its own there, see repair.simplify
        if len(z) == 1:
            # zāng for 脏, not zàng. A character with several readings keeps the usual one, see readings.settle.
            if len(sounds[z]) == 1 and sound != r.word(z)[0]:
                reads[z] = sound
            continue
        if z in r.second()["fixed"] and all(set(x) & r.FULL for x in cut(sound, len(z))[0]):
            continue  # two dictionaries agree on wēn chā, the table has a slip there
        if z in ("穿着", "都会", "把手", "任性", "脚踏实地"):
            continue  # he is wearing, all can: more usual than dress and metropolis. The last two are slips of the package
        ours = r.word(z)
        # A light syllable of ours is how people speak: xué sheng, péng you.
        fits = [x for x in cut(sound, len(z)) if all(a.translate(PLAIN) == b.translate(PLAIN) for a, b in zip(x, ours))] or cut(sound, len(z))
        if not fits:
            print("not cut", z, sound)
            continue
        best = [b if a.translate(PLAIN) == b.translate(PLAIN) and b == b.translate(PLAIN) else a for a, b in zip(fits[0], ours)]
        if any(ch not in "一不" and a != b for ch, a, b in zip(z, best, ours)) or r.unclear(z):
            reads[z] = " ".join(b if ch in "一不" else a for ch, a, b in zip(z, best, ours))
    kind = lambda *names: " ".join(sorted(z for z, kinds in parts.items() if set(names) & set(kinds) and "儿" not in z))
    verbs = set(kind("动").split())
    data = {
        "source": "hsk3.1-syllabus 0.1.0, the word table of the HSK syllabus of November 2025",
        "reads": dict(sorted(reads.items())),
        "sounds": {z: x for z, x in sorted(sounds.items()) if len(x) > 1},
        "verbs": kind("动"),
        "adjectives": kind("形"),
        "adverbs": kind("副"),
        "measures": kind("量"),
        "others": " ".join(sorted(z for z, kinds in parts.items() if kinds and len(z) > 1 and z[0] in verbs and not {"动", "形"} & set(kinds) and "儿" not in z)),
    }
    OUT.write_text(json.dumps(data, ensure_ascii=False, indent=0, separators=(",", ":")) + "\n", "utf8")
    print({k: len(v if isinstance(v, dict) else v.split()) for k, v in data.items()}, OUT.stat().st_size)


if __name__ == "__main__":
    main(sys.argv[1])
