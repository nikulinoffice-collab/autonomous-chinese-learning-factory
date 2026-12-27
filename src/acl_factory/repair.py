"""Reading an answer of a model: strict JSON, simplified characters, the allowed length of a line."""

import json
import re
from pathlib import Path

from . import tale


def compact(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


_CHARACTERS = json.loads(Path(__file__).with_name("simplified.json").read_text("utf8"))
_SIMPLER = str.maketrans(_CHARACTERS["from"], _CHARACTERS["to"])


# 儿 is a syllable of its own only in these: 女儿, 儿子, 儿童.
CURL = re.compile("(?<=[一-鿿])(?<![女婴幼孤胎少育小托])儿(?![子童女歌科媳时孙])")
PLAINER = {"哪儿": "哪里", "这儿": "这里", "那儿": "那里", "一块儿": "一起", "甚么": "什么"}


def straight(z):
    """哪儿 becomes 哪里, 一点儿 becomes 一点. The voice says one syllable for every character, so nǎr would be nǎ ér."""
    for curled, plain in PLAINER.items():
        z = re.sub(curled + "(?![子童女歌科媳时孙])" * (curled[-1] == "儿"), plain, z)
    return CURL.sub("", z)


def simplify(value):
    """什麼 becomes 什么 everywhere in an answer. Free models mix both scripts, and the words of the course are simplified."""
    if isinstance(value, str):
        from .story import unlabelled

        return straight(unlabelled(value.translate(_SIMPLER)))
    if isinstance(value, list):
        return [simplify(x) for x in value]
    if isinstance(value, dict):
        return {k: simplify(v) for k, v in value.items()}
    return value


def unique_object(items):
    obj = dict(items)
    if len(obj) != len(items):
        raise ValueError("duplicate keys")
    return obj


def decode(raw):
    obj = json.loads(
        raw.strip().removeprefix("```json").removesuffix("```"),
        object_pairs_hook=unique_object,
        parse_constant=lambda _: None,
    )
    if not isinstance(obj, dict):
        raise ValueError("schema")  # noqa: TRY004
    compact(obj).encode()
    return simplify(obj)


def bounds(field, plan):
    if field == "words":
        return 1, 4
    if tale.told(plan) and field == "dialogs":
        return 4, tale.LINE
    return (1 if field == "dialogs" else 2), min(16, plan["limit"] + 2)
