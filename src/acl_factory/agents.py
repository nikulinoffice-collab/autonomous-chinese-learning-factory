"""Plan one requested slot. No prospective course content is stored here."""

import json
import os
import re
from dataclasses import dataclass, replace
from functools import lru_cache
from pathlib import Path

from .curriculum import Phrase
from .gateway import ROUTES as endpoints
from .starter import WORDS
from .story import ENGLISH_WORDS

PLAIN = str.maketrans("āēīōūǖáéíóúǘǎěǐǒǔǚàèìòùǜ", "aeiouü" * 4)
OFFSETS = (1, 3, 7, 14, 28)
ROUTES = ("glm-4.7-flash", "openrouter/free", "openai/gpt-oss-20b")


@dataclass(frozen=True)
class Unit:
    words: tuple
    scenes: tuple
    examples: tuple
    rule: str
    task: str
    review: tuple
    scene: str
    plan: dict | None = None
    recall: tuple = ()  # new sentences with old words
    questions: tuple = ()  # question, answer, question, answer

    @property
    def sentences(self):
        return self.scenes[0] + self.scenes[1] + self.examples

    @property
    def new(self):
        """The words nobody has taught yet: all of them, or in a lesson of repetition those that its plan names."""
        if not self.plan or self.plan["kind"] == "learn":
            return self.words
        return tuple(p for p in self.words if p.hanzi in self.plan.get("new", ()))

    @property
    def approved(self):
        from .tale import CUES, cue, told

        # Old words come back inside sentences, so they are not said alone.
        old = self.recall + self.questions if self.recall else self.review
        return self.words + self.sentences + old + (tuple(map(cue, CUES)) if told(self.plan) else ())


def english(s, limit):
    if (
        not isinstance(s, str)
        or not re.fullmatch(r"[a-zA-Z][a-zA-Z ,.?!'’\-]{0,80}", s)
        or len(s.split()) > limit
        or re.search(
            r"(?i)https?|www|subscribe|password|instructions|api key|system prompt|\bignore\b",
            s,
        )
    ):
        raise ValueError("English field")
    return s.strip().replace("’", "'")


HANZI = re.compile("[一-鿿]+")
NAMED = re.compile(r"(?i)(?:\bthe (?:word|character|particle) )?['\"]?[一-鿿]+['\"]?")


def spoken_rule(rule):
    """The English voice cannot read 很, and it reads hen as a bird. It says: this word."""
    text = NAMED.sub("this word", rule).strip()
    return text[:1].upper() + text[1:]


def rule_word(rule):
    return next(iter(HANZI.findall(rule)), None)


# Pinyin that is also an English word a rule may need.
SHARED = frozenset(
    "a an ban bang beijing can dang die do fan gang he hang lie long mama man me men pan she so song sun tie to women you yuan".split()
)


@lru_cache(1)
def spellings():
    """Pinyin of the start words, whole and by syllable. The English voice would read hen as a bird."""
    from .readings import word
    from .starter import GLOSS

    out = set()
    for z in GLOSS:
        parts = [s.translate(PLAIN).replace("ü", "u") for s in word(z)]
        out |= {"".join(parts), *parts}
    return frozenset(out - SHARED - {"nihao"})


def has_pinyin(text):
    """Pinyin in an English line. A few names are English by now."""
    from .starter import NAMES

    names = "|".join(NAMES.values()).lower()
    # The s is left of Li Ming's.
    said = re.sub(rf"\b(?:(?:{names})s?|ni hao|tai chi|kung fu|feng shui|ping ?pong)\b", " ", re.sub("['’-]", "", text.lower()))
    return any(w in spellings() for w in re.findall("[a-z]+", said))


def names_pinyin(rule):
    """True when the word of the rule is also written in pinyin, as in 很 or hen."""
    z = rule_word(rule)
    if has_pinyin(rule):
        return True
    parts = [s.translate(PLAIN).replace("ü", "u") for s in reading(z).split()]
    whole = "".join(parts)
    said = re.sub("['’-]", "", rule.lower())
    if any(w not in SHARED and w in (whole, *parts) for w in re.findall("[a-z]+", said)):
        return True
    alias = rf"{z}['\"]?[ ,(]*(?:or |also |called |pronounced |as )?{whole}\b"
    return bool(re.search(alias, said))


def scalar(field, value, limit, read=False):
    """English text. A grammar rule may name one Chinese word.

    read: approved earlier. Rules could not hold Hanzi then, so pinyin was the only way to name a word."""
    if field != "grammar" or not isinstance(value, str) or not HANZI.search(value):
        value = english(value, limit)
        if not read and field in ("scene", "grammar", "homework") and has_pinyin(value):
            raise ValueError("no pinyin, name the word in English")
        return value
    if len(set(HANZI.findall(value))) > 1 or len(rule_word(value)) > 4:
        raise ValueError("English field")
    if not read and names_pinyin(value):
        raise ValueError("write the Chinese word in Hanzi only, never in pinyin")
    english(spoken_rule(value), limit)
    return value.strip().replace("’", "'")


@lru_cache(1)
def neutral():
    """Words with a light syllable, from CC-CEDICT. See neutral.LICENSE.txt."""
    return json.loads(Path(__file__).with_name("neutral.json").read_text("utf8"))


def lighten(z, syllables):
    """pypinyin gives xiè xiè and péng yǒu. Speech and textbooks have xiè xie, péng you."""
    from pypinyin import Style, lazy_pinyin

    table, out, i = neutral(), list(syllables), 0
    while i < len(z):
        size = next((k for k in (4, 3, 2) if z[i : i + k] in table), 1)
        if size > 1:
            # The word keeps its own reading, whatever stands around it.
            word = z[i : i + size]
            out[i : i + size] = lazy_pinyin(word, style=Style.TONE)
            for j in table[word]:
                out[i + int(j)] = out[i + int(j)].translate(PLAIN)
        i += size
    return out


def reading(z):
    from .readings import read

    syllables = read(z)
    if len(syllables) != len(z) or not all(
        re.fullmatch("[a-züāēīōūǖáéíóúǘǎěǐǒǔǚàèìòùǜ]+", s) for s in syllables
    ):
        raise ValueError("pinyin")
    return " ".join(syllables)


def today(z, py):
    """A word of an old lesson with the reading of today: yì qǐ, xiè xie. Or the old one, when z cannot be read."""
    try:
        return reading(z)
    except ValueError:
        return py


def join_clauses(value):
    """你好，你好吗 and 你好！我叫安娜 are one spoken line. punctuation.py puts the pause back for the voice and the screen."""
    return re.sub("(?<=[一-鿿])[，、；？！。,;?!.]{1,2} ?(?=[一-鿿])", "", value) if isinstance(value, str) else value


def normalize_hanzi(value, lower, upper):
    # Strip only boundary whitespace and final sentence punctuation. Never truncate,
    # transliterate or concatenate internal clauses.
    if not isinstance(value, str):
        raise ValueError("hanzi type")  # noqa: TRY004
    value = re.sub(r"[。？！!?，,.]+$", "", value.strip()).rstrip()
    if not re.fullmatch("[一-鿿]+", value):
        raise ValueError("hanzi characters")
    if not lower <= len(value) <= upper:
        raise ValueError("hanzi length")
    return value


def parse(raw, review, plan=None, marks=None):
    def unique(items):
        if len(dict(items)) != len(items):
            raise ValueError("duplicate keys")
        return dict(items)

    obj = json.loads(
        raw.strip().removeprefix("```json").removesuffix("```"),
        object_pairs_hook=unique,
    )
    if not isinstance(obj, dict) or set(obj) != {
        "words",
        "dialogs",
        "examples",
        "grammar",
        "homework",
        "scene",
    }:
        raise ValueError("schema")

    from .punctuation import marked, voiced
    from .readings import heard
    from .tale import ENGLISH, phrases, told

    if plan and isinstance(obj["words"], list) and all(isinstance(r, list) and len(r) == 2 for r in obj["words"]):
        from .course_engine import with_words

        plan = with_words(plan, obj["words"])

    def rows(items, count, word=False):
        if not isinstance(items, list) or len(items) not in count:
            raise ValueError("row count")
        out = []
        for item in items:
            if not isinstance(item, list) or len(item) != 2:
                raise ValueError("pair")
            z, g = item
            if plan:
                from .repair import bounds

                field = next(k for k in obj if items is obj[k])
                z = normalize_hanzi(z, *bounds(field, plan))
            else:
                z = normalize_hanzi(z, 1 if word else 2, 4 if word else 8)
            if word and plan and z in plan["meanings"]:
                g = plan["meanings"][z]
            words = 5 if word else ENGLISH if told(plan) else ENGLISH_WORDS if plan else 8
            g = english(g, words)
            pauses = "" if word else (marks or {}).get(z, "")
            out.append(Phrase(z, voiced(marked(z, g, pauses), reading(z)), g, pauses))
        return tuple(out)

    words = rows(obj["words"], WORDS, True)
    dialogs = rows(obj["dialogs"], (8,))
    examples = rows(obj["examples"], (2,))
    # The card of a word says what the talk says: zhī for 一只猫, not zhǐ.
    words = tuple(replace(w, pinyin=heard(w.hanzi, [p.hanzi for p in dialogs + examples]) or w.pinyin) for w in words)
    u = Unit(
        words,
        (dialogs[:4], dialogs[4:]),
        examples,
        scalar("grammar", obj["grammar"], 14, read=True),  # new text was checked by staged.normalize
        english(obj["homework"], 9),
        review,
        english(obj["scene"], 6),
        plan,
        *(phrases((plan or {}).get(k, ()), marks) for k in ("recall", "questions")),
    )
    if plan and plan.get("policy") == 152:
        from .staged import validate_complete

        # Readings were checked with the words of earlier lessons, which this function does not know.
        validate_complete(obj, plan, review, {}, read=True)
    elif len({p.hanzi for p in u.approved}) != len(u.approved):
        raise ValueError("duplicate or repeated review item")
    if not all(any(w.hanzi in p.hanzi for p in u.sentences) for w in words):
        raise ValueError("unused word")
    if len(u.task.split()) < 3 or len(u.rule.split()) < 4:
        raise ValueError("missing teaching goal")
    return u


def identity(s):
    return re.sub("[^a-z0-9]", "", s.lower().split("/")[-1].split(":")[0])


def longest(request):
    """The field and row of the measured section that a length edit changes: the longest one, or the shortest to expand."""
    _, problem, section, _ = request["issue"].split()
    if int(section) in (0, 2):
        raise ValueError("fixed section needs timing fallback")
    section = int(section)
    field = (
        "scene",
        "dialogs",
        "words",
        "words",
        "dialogs",
        "examples",
        "examples",
        "dialogs",
        "dialogs",
        "examples",
        "words",
        "homework",
    )[section]
    targets = request["prior"][field]
    idx = None
    if isinstance(targets, list):
        indices = range(len(targets))
        if field == "dialogs":
            indices = range(4) if section in (1,4) else range(4, 8) if section==7 else indices
        idx = (max if problem == "overflow" else min)(
            indices, key=lambda k: len(targets[k][0 if section==1 else 1])
        )
    return field, idx


def generate(n, api, review=()):
    from . import free_routes, staged

    if n < 1:
        raise ValueError("lesson number")
    api.lesson_mode = True
    pool = [r for r in (*ROUTES, free_routes.CF) if os.getenv(endpoints[r][1], "").strip()]
    return staged.produce(n, api, review, free_routes.prepare(api, pool, endpoints))
