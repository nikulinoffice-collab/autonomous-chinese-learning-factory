"""Trial outside the factory: a talk in two easy requests, a line and its answer, by any free model.

The code remembers what the models forget: who speaks, what is already told and what waits for an answer.
Every request goes to the next model, so the second half of a talk is written by another one than the first.

    python scripts/pair_trial.py show          prints the requests, sends nothing
    python scripts/pair_trial.py go OUT        20 requests at most, answers go to the new file OUT. Ask the owner first.

Fixed before sending: 16 requests write talks, a refused step goes to the next model. The way works if at least
5 finished talks are natural when a person reads them. 4 requests test reviewers: each reads four talks, two of
them broken by the code. Who misses a broken talk or refuses a good one cannot approve lessons.
"""

import itertools
import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]

from script_trial import fetch

from acl_factory import course_engine, model_routing, starter, story
from acl_factory import dialogue_generation as dg
from acl_factory.section_repair import tidy

WRITING, REVIEWING, ROOM = 16, 4, 2000
# Strong ones are left out on purpose: this trial is about the others.
STRONG = ("gpt-oss", "ultra")
PLAN = course_engine.prepare([], {})[0]
FIRST = [z for z, _ in starter.POOL[: starter.OPEN]]
LATER = [z for z, _ in starter.POOL[: 2 * starter.OPEN]]
MEET, AGAIN = "meet for the first time", "know each other and meet again later that day"
JOBS = [
    (("李明", "王芳"), MEET, starter.FIRST_GOALS[0], FIRST, 0),
    (("安娜", "汤姆"), AGAIN, "one asks how the other is", FIRST, 1),
    (("王芳", "安娜"), MEET, starter.FIRST_GOALS[0], FIRST, 0),
    (("汤姆", "李明"), AGAIN, "one offers the other something to drink", LATER, None),
    (("汤姆", "王芳"), MEET, starter.FIRST_GOALS[0], FIRST, 0),
    (("李明", "安娜"), AGAIN, "one asks how the other is", FIRST, 1),
    (("安娜", "王芳"), AGAIN, "one finds out whose thing this is", LATER, None),
    (("王芳", "李明"), AGAIN, "one finds out what the other likes to eat", LATER, None),
]


def called(z):
    return f"{starter.NAMES[z]} ({z})"


def told(people, rows):
    """What nobody may ask again, and what waits for an answer. The models lose this, the code does not."""
    known = []
    for i, z in enumerate(people):
        if any(m[1] == z for r in rows[i::2] for m in story.SELF.finditer(r[0])):
            known.append(f"{starter.NAMES[z]} has told the name")
    asked = [r[0] for r, reply in zip(rows, rows[1:], strict=False) if story.asks(r[0]) and reply]
    known += [f"{q} is asked and answered" for q in asked]
    return known


def request(people, where, goal, words, rows, shown=()):
    a, b = map(called, people)
    rules = (
        "Say what a Chinese speaker would really say, in the easiest words, "
        f"2-{PLAN['turn_max']} simplified Hanzi a line, names not counted. "
        f"Use only these words and the two names: {' '.join(words)}. "
        "Never put the speaker's name before a line. Give 3 different versions, each line with its natural US English. "
        'Return JSON only: {"versions":[[["ZH","EN"],["ZH","EN"]],[["ZH","EN"],["ZH","EN"]],[["ZH","EN"],["ZH","EN"]]]}'
    )
    if not rows:
        return f"{a} and {b} {where}. In their short talk {goal}. Write only how it begins: one line by {a}, then the answer of {b}. They come to the point at once. " + rules
    text = f"{a} and {b} {where}. In their short talk {goal}. They have said: "
    text += " ".join(f"{starter.NAMES[people[i % 2]]}: {z}" for i, z in enumerate(shown)) + " "
    if known := told(people, rows):
        text += "Already clear, so nobody asks or says it again: " + "; ".join(known) + ". "
    text += f"Write the last two lines. {a} " + ("first answers this question" if story.asks(rows[-1][0]) else "reacts to the last line")
    return text + f". Then {b} answers and closes the talk, with no question. " + rules


def refused(rows, part):
    """Why these lines cannot be used, by the rules of the factory."""
    clean = []
    for row in rows:
        try:
            row = dg.row_value(row, PLAN)
        except (TypeError, ValueError, KeyError, IndexError) as exc:
            return f"unreadable {exc}", None
        why = starter.defect(row[0], PLAN, {*starter.GLOSS}) or starter.misnamed(*row) or story.unsaid(*row)
        if why:
            return f"{row[0]}: {why}", None
        if row[0] in [r[0] for r in clean]:
            return f"{row[0]}: said twice", None
        clean.append(row)
    if len(clean) == 2 and not any(story.asks(z) or story.SELF.search(z) for z, _ in clean):
        return "nobody asks or tells anything", None
    if bad := story.crossed(clean) if len(clean) < 4 else story.scene(clean, story.MIN_FIRST):
        return next(iter(bad.values())), None
    if part is not None and (off := starter.off_goal(PLAN, {}, part, [z for z, _ in clean])):
        return off, None
    return None, clean


def versions(text):
    found = re.search(r"\{.*\}", text or "", re.S)
    try:
        data = json.loads(found[0]) if found else {}
    except ValueError:
        return []
    out = []
    for v in data.get("versions", []) if isinstance(data, dict) and isinstance(data.get("versions"), list) else []:
        if isinstance(v, dict):
            v = list(v.values())
        if isinstance(v, list):
            out.append(tidy({"dialogs": dg.repair.simplify(v)})["dialogs"])
    return out


def body(model, text, params, thinks):
    out = {"model": model, "messages": [{"role": "user", "content": text}], "max_tokens": ROOM, "provider": {"max_price": {"prompt": 0, "completion": 0}}}
    if "response_format" in params:
        out["response_format"] = {"type": "json_object"}
    if "reasoning" in params:
        out["reasoning"] = {"effort": "low"} if thinks else {"enabled": False}
        if thinks is False:
            out.pop("reasoning")
    return out


def exams():
    """Four talks for a reviewer: good ones that were read, and the same kind with two answers swapped by the code."""
    good = [t["rows"] for t in json.loads((ROOT / "tests/labelled_talks.json").read_text()) if t["good"] and story.asks(t["rows"][0][0])]
    picked = list({r[0][0] + r[1][0]: r for r in good}.values())[:8]
    broken = [[r[0], r[3], r[2], r[1]] for r in picked]
    return [([broken[i], picked[i + 1], picked[i + 2], broken[i + 3]], [False, True, True, False]) for i in (0, 4)]


def question(talks):
    text = "Four separate short talks between two people, A and B. In a good talk every line answers or follows from the line just before it. In a broken talk an answer does not fit its question. "
    for n, rows in enumerate(talks, 1):
        text += f"Talk {n}: " + " ".join(f"{'AB'[i % 2]}: {z}" for i, (z, _) in enumerate(rows)) + " "
    return text + 'Return JSON only, good or broken for each talk: {"1":"...","2":"...","3":"...","4":"..."}'


class Asker:
    def __init__(self, models, out):
        self.models, self.out, self.used, self.gone, self.log = models, out, 0, {}, []
        self.turn = itertools.cycle(models)

    def next(self):
        for model in itertools.islice(self.turn, len(self.models)):
            if model not in self.gone:
                return model
        return None

    def ask(self, model, text, kind):
        self.used += 1
        try:
            status, data, _ = fetch("/api/v1/chat/completions", os.getenv("OPENROUTER_API_KEY"), body(model, text, self.models.params[model], self.models.thinking.get(model)))
            choice = (data.get("choices") or [{}])[0] if status == 200 else {}
            answer = (choice.get("message") or {}).get("content")
        except (OSError, ValueError, TypeError, AttributeError) as exc:
            status, answer, choice, data = 0, None, {}, {"error": type(exc).__name__}
        if status != 200 or not answer:
            self.gone[model] = status  # it does not answer now, the others go on
        self.log.append({"n": self.used, "kind": kind, "model": model, "status": status, "finish": choice.get("finish_reason"), "request": text, "answer": answer})
        self.out.write_text(json.dumps(self.log, ensure_ascii=False, indent=1))
        return answer


def run(out):
    if out.exists():
        raise SystemExit(f"{out} exists")
    _, data, _ = fetch("/api/v1/models")
    every = model_routing.catalogue(data["data"])
    weak = model_routing.Catalogue(m for m in every if not any(x in m for x in STRONG))
    weak.params, weak.thinking = every.params, every.thinking
    # Those that must think come last: their thinking may use up a short answer.
    weak.sort(key=lambda m: (m in weak.thinking, m))
    asker, talks = Asker(weak, out), []
    for people, where, goal, words, part in JOBS:
        rows, by, shown, failed = [], [], [], 0
        while len(rows) < 4 and failed < 3 and asker.used < WRITING and (model := asker.next()):
            answer = asker.ask(model, request(people, where, goal, words, rows, shown), f"lines {len(rows) + 1}-{len(rows) + 2}")
            reasons, taken = [], False
            for v in versions(answer):
                why, clean = refused([*rows, *v], part) if len(v) == 2 else ("not two lines", None)
                if clean:
                    rows, by, taken = clean, [*by, model], True
                    shown += [str(r[0]) for r in v]
                    break
                reasons.append(why)
            failed += bool(answer) and not taken
            asker.log[-1].update(taken=taken, refused=reasons)
            print(asker.used, model, asker.log[-1]["status"], "taken" if taken else "refused", reasons, flush=True)
        talks.append({"goal": goal, "people": people, "rows": rows, "by": by})
    for (four, right), model in zip([*exams(), *exams()][:REVIEWING], itertools.islice((m for m in sorted(weak, key=lambda m: ("nano" not in m, "super" not in m)) if m not in asker.gone), REVIEWING), strict=False):
        answer = asker.ask(model, question(four), "exam")
        said = re.findall(r'"?([1-4])"?\s*:\s*"(good|broken)"', answer or "")
        asker.log[-1]["right"] = right
        print(asker.used, model, asker.log[-1]["status"], "exam", said, "should be", ["good" if r else "broken" for r in right], flush=True)
    out.write_text(json.dumps({"requests": asker.log, "talks": talks}, ensure_ascii=False, indent=1))
    for t in talks:
        print("\n", t["goal"], len(t["rows"]), "lines", t["by"])
        for i, (z, e) in enumerate(t["rows"]):
            print("  ", "AB"[i % 2] + ":", z, "|", e)


def show():
    people, where, goal, words, _ = JOBS[0]
    print(request(people, where, goal, words, []), "\n")
    print(request(people, where, goal, words, [["你好我是李明", ""], ["你好我是王芳", ""]], ["你好，我是李明。", "你好，我是王芳。"]), "\n")
    print(request(JOBS[1][0], *JOBS[1][1:4], [["你好吗", ""], ["我很好你呢", ""]], ["你好吗？", "我很好，你呢？"]), "\n")
    for four, right in exams():
        print(question(four), right, "\n")


if __name__ == "__main__":
    if sys.argv[1:2] == ["go"] and len(sys.argv) == 3:
        run(Path(sys.argv[2]))
    else:
        show()
