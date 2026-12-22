"""Rebuild src/acl_factory/neutral.json from a CC-CEDICT text file (.txt or .gz).

    python tools/build_neutral.py cedict_1_0_ts_utf-8_mdbg.txt.gz

pypinyin gives every syllable its dictionary tone, so xièxie became xiè xiè. The table
keeps only words where CC-CEDICT differs by a light syllable. A word with several
readings is left out, except for the few everyday ones listed in PREFER.
"""

import gzip
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

from pypinyin import Style, lazy_pinyin

OUT = Path(__file__).parents[1] / "src/acl_factory/neutral.json"
PREFER = {w: "1" for w in ("东西", "地方", "多少", "告诉", "便宜", "意思")}


def main(path):
    opened = gzip.open(path, "rt", encoding="utf8") if path.endswith(".gz") else open(path, encoding="utf8")
    readings = defaultdict(set)
    with opened as source:
        for line in source:
            m = re.match(r"\S+ ([一-鿿]{2,4}) \[([^\]]+)\]", line)
            if m:
                readings[m[1]].add(m[2].lower().replace("u:", "v"))
    table = {}
    for word, found in readings.items():
        if len(found) != 1:
            continue
        parts = next(iter(found)).split()
        ours = lazy_pinyin(word, style=Style.TONE3, neutral_tone_with_five=True, v_to_u=False)
        if len(parts) != len(word) or len(ours) != len(word):
            continue
        if [p[:-1] for p in parts] != [p[:-1] for p in ours]:
            continue
        light = "".join(str(i) for i, (a, b) in enumerate(zip(parts, ours)) if a[-1] == "5" != b[-1])
        if light:
            table[word] = light
    table.update(PREFER)
    table = dict(sorted(table.items()))
    OUT.write_text(json.dumps(table, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf8")
    print(len(table), "words")


if __name__ == "__main__":
    main(sys.argv[1])
