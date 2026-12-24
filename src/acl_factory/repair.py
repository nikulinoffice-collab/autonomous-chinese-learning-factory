"""Reading an answer of a model: strict JSON, simplified characters, the allowed length of a line."""

import json
from pathlib import Path


def compact(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


_CHARACTERS = json.loads(Path(__file__).with_name("simplified.json").read_text("utf8"))
_SIMPLER = str.maketrans(_CHARACTERS["from"], _CHARACTERS["to"])


def simplify(value):
    """什麼 becomes 什么 everywhere in an answer. Free models mix both scripts, and the words of the course are simplified."""
    if isinstance(value, str):
        return value.translate(_SIMPLER).replace("甚么", "什么")
    if isinstance(value, list):
        return [simplify(x) for x in value]
    if isinstance(value, dict):
        return {k: simplify(v) for k, v in value.items()}
    return value


def decode(raw):
    def unique(items):
        if len(dict(items)) != len(items):
            raise ValueError("duplicate keys")
        return dict(items)

    obj = json.loads(
        raw.strip().removeprefix("```json").removesuffix("```"),
        object_pairs_hook=unique,
        parse_constant=lambda _: None,
    )
    if not isinstance(obj, dict):
        raise ValueError("schema")  # noqa: TRY004
    compact(obj).encode()
    return simplify(obj)


def bounds(field, plan):
    if field == "words":
        return 1, 4
    return (1 if field == "dialogs" else 2), min(16, plan["limit"] + 2)
