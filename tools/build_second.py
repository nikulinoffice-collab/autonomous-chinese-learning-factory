"""Rebuild src/acl_factory/second.json, the second opinion about readings.

    npm pack pinyin-pro && tar xzf pinyin-pro-*.tgz
    python tools/build_second.py cedict_1_0_ts_utf-8_mdbg.txt.gz package

The worker reads with the word list of pypinyin. Two other sources are compared with it here,
once, so the worker needs neither of them:
  fixed  pypinyin lists the word, CC-CEDICT and pinyin-pro both read it another way
  other  CC-CEDICT knows a reading that a listener would call different
  guard  plain words pypinyin does not list, whose end or start it would join to a course word:
         美国 + 都 became 美 + 国都
"""

import gzip
import json
import re
import subprocess
import sys
from collections import defaultdict
from pathlib import Path

from pypinyin.contrib.tone_convert import to_tone

sys.path.insert(0, str(Path(__file__).parents[1] / "src"))

from acl_factory import readings as r

OUT = Path(__file__).parents[1] / "src/acl_factory/second.json"
NODE = (
    "const {pinyin}=require(process.argv[1]);const z=JSON.parse(require('fs').readFileSync(0));"
    "console.log(JSON.stringify(z.map(x=>pinyin(x,{type:'array',toneSandhi:false}))))"
)


def cedict(path):
    found = defaultdict(set)
    opened = gzip.open(path, "rt", encoding="utf8") if path.endswith(".gz") else open(path, encoding="utf8")
    with opened as source:
        for line in source:
            m = re.match(r"\S+ ([一-鿿]{2,5}) \[([^\]]+)\]", line)
            parts = m and [re.sub("5$", "", x.lower().replace("u:", "v")) for x in m[2].split()]
            if parts and len(parts) == len(m[1]):
                found[m[1]].add(tuple(to_tone(x) for x in parts))
    return {w: sorted(x) for w, x in sorted(found.items()) if w not in r.course()}


def differs(w, a, b):
    return len(a) == len(b) and any(c not in "一不" and r.apart(x, y) for c, x, y in zip(w, a, b))


def edges():
    """Rests of dictionary words that swallow a course word with another sound."""
    ends, starts = set(), set()
    for v in r.listed():
        if len(v) in (2, 3) and v not in r.course() and r.lexical(v):
            sound = r.word(v)
            for c in r.course():
                k = len(c)
                if k < len(v):
                    own = r.word(c)
                    if v.endswith(c) and any(map(r.apart, sound[-k:], own)):
                        ends.add(v[:-k])
                    if v.startswith(c) and any(map(r.apart, sound[:k], own)):
                        starts.add(v[k:])
    return tuple(ends), tuple(starts)


def main(path, package):
    # Compare with the bare word list, not with the previous result.
    r.second = lambda: {"fixed": {}, "other": {}, "guard": frozenset()}
    r.word.cache_clear()
    words = cedict(path)
    other = {w: x for w, x in words.items() if any(differs(w, y, r.word(w)) for y in x)}
    asked = [w for w, x in other.items() if len(x) == 1 and w in r.listed()]
    entry = str(Path(package).resolve() / "dist/index.js")
    third = subprocess.run(
        ["node", "-e", NODE, entry], input=json.dumps(asked), capture_output=True, text=True, check=True
    )
    fixed = {}
    for w, vote in zip(asked, json.loads(third.stdout)):
        says = other[w][0]
        if len(vote) == len(w) and not differs(w, vote, says):
            fixed[w] = {str(i): s for i, (c, s, o) in enumerate(zip(w, says, r.word(w))) if c not in "一不" and r.apart(s, o)}
            del other[w]
    ends, starts = edges()
    guard = [
        w for w in words
        if len(w) in (2, 3) and w not in r.listed() and w not in other and not set(w) & (r.SPLIT | set("一不"))
        and r.splits(w) is None and (w.endswith(ends) or w.startswith(starts))
    ]
    data = {"fixed": fixed, "other": {w: [" ".join(y) for y in x] for w, x in other.items()}, "guard": guard}
    OUT.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf8")
    print({k: len(v) for k, v in data.items()}, OUT.stat().st_size // 1000, "KB")


if __name__ == "__main__":
    main(*sys.argv[1:])
