"""Trial outside the factory: can free models plan the course themselves, wherever it stands?

A model sees only what the learner has finished and says what comes next: a title and two goals for each lesson.
No topic is hinted at, not for the first lesson either. The course grows from the answers of the models.
Another model then reads a plan and finds the lesson that comes too early. One such lesson is planted by the
code: it comes from the plan for lessons 61 to 65.

    python scripts/plan_trial.py show          prints the requests, sends nothing
    python scripts/plan_trial.py go OUT        12 requests at most, answers go to the new file OUT. Ask the owner first.

Fixed before sending, judged by reading. The plan works if at least two models of three begin with a greeting or
names, the lessons grow harder from place to place, and no lesson repeats an earlier one. The check works if it
finds the planted lesson at least twice in three tries and refuses at most one good lesson each time.
"""

import json
import os
import re
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]

from script_trial import fetch, groq_models

from acl_factory import model_routing, starter

CALLS, ROOM = 12, 2000
NANO, SUPER, LIGHT = "nemotron-3-nano", "nemotron-3.5-super", "nemotron-3.5-lightning"
LARGE, SMALL, QWEN = "gpt-oss-120b", "gpt-oss-20b", "qwen3.8"
# Who is asked first at each step. Whoever does not answer is left out and the next one goes on.
START = ((NANO, LIGHT), (LARGE, SMALL), (QWEN, SUPER))  # asked at the same time, so no model is in two of them
LATER = (SUPER, SMALL, NANO, LARGE, QWEN, LIGHT)
CHECK = (QWEN, NANO, SUPER, LARGE, SMALL)


def request(done, count, goals=True):
    learner = (
        "The learner has finished these lessons, in this order: " + "; ".join(done) + f". That is about {8 * len(done)} words."
        if done
        else "The learner is at the very beginning and does not know one word of Chinese."
    )
    line = "Title | what one person finds out from the other in talk 1 | what one person finds out from the other in talk 2" if goals else "Title"
    return (
        "You plan a video course of spoken Chinese for Americans. One lesson teaches about 8 new words and has two short talks between two people. "
        f"{learner} What does this learner need next? Plan the next {count} lessons. "
        "Each lesson is one small step harder than the lesson before and builds on the finished ones. "
        "Each teaches something people really say to each other. No lesson repeats an earlier one. "
        "A title starts with How to and has 3 to 6 words. "
        f"Write {count} lines and nothing else, one lesson a line, in English: {line}"
    )


def lessons(text, count):
    """The planned lessons, whatever the model puts around them."""
    out = []
    for line in (text or "").splitlines():
        parts = [re.sub(r"[*_`#]+", "", x).strip(" -.\t") for x in line.strip().strip("|").split("|")]
        parts = [x for x in parts if x and not re.fullmatch(r"\d+", x)]
        if not parts:
            continue
        title = re.sub(r"^(?:lesson\s*)?\d+\s*[.):-]*\s*", "", parts[0], flags=re.IGNORECASE).strip(" \"'")
        if starter.TITLE.match(title) and title not in [x[0] for x in out]:
            out.append([title, *parts[1:3]])
    return out if len(out) == count else []


def question(done, plan):
    text = "A video course teaches spoken Chinese from zero. "
    text += "Finished lessons: " + "; ".join(done) + ". " if done else "The learner does not know one word yet. "
    text += "Planned next: " + " ".join(f"{i}. {x[0]}." for i, x in enumerate(plan, 1))
    keys = ",".join(f'"{i}":"..."' for i in range(1, len(plan) + 1))
    return (
        text + " For each planned lesson decide: ok, early or repeat. early means that it needs much simpler talk first that the learner has not had. "
        "repeat means that a finished lesson already teaches the same. Return JSON only: {" + keys + "}"
    )


def body(model, text, params, thinks):
    out = {"model": model, "messages": [{"role": "user", "content": text}], "max_tokens": ROOM}
    if ":free" not in model:
        return out | {"reasoning_effort": "none" if "qwen" in model else "low"}
    out["provider"] = {"max_price": {"prompt": 0, "completion": 0}}
    if "reasoning" in params and thinks is not False:
        out["reasoning"] = {"effort": "low"} if thinks else {"enabled": False}
    return out


class Asker:
    def __init__(self, models, params, thinking, out):
        self.models, self.params, self.thinking, self.out = models, params, thinking, out
        self.used, self.gone, self.log, self.lock = 0, set(), [], threading.Lock()

    def ask(self, order, text, kind, read):
        """Go through the models until one gives an answer that can be read."""
        for name in order:
            model = next((m for m in self.models if name in m), None)
            if not model or model in self.gone:
                continue
            with self.lock:
                if self.used >= CALLS:
                    return None, None
                self.used += 1
                number = self.used
            groq = ":free" not in model
            path, key = ("/openai/v1/chat/completions", "GROQ_API_KEY") if groq else ("/api/v1/chat/completions", "OPENROUTER_API_KEY")
            choice, answer = {}, None
            try:
                status, data, _ = fetch(path, os.getenv(key), body(model, text, self.params.get(model, ()), self.thinking.get(model)))
                choice = (data.get("choices") or [{}])[0] if status == 200 else {}
                answer = (choice.get("message") or {}).get("content")
            except (OSError, ValueError, TypeError, AttributeError) as exc:
                status = type(exc).__name__
            if not answer:
                self.gone.add(model)
            found = read(answer)
            with self.lock:
                self.log.append({"n": number, "kind": kind, "model": model, "status": status, "finish": choice.get("finish_reason"), "request": text, "answer": answer, "read": found})
                self.out.write_text(json.dumps(self.log, ensure_ascii=False, indent=1))
            print(number, kind, model, status, "read" if found else "not read", flush=True)
            if found:
                return model, found
        return None, None


def verdicts(text):
    return dict(re.findall(r'"([1-9])"\s*:\s*"(ok|early|repeat)"', text or "")) or None


def run(out):
    if out.exists():
        raise SystemExit(f"{out} exists")
    _, data, _ = fetch("/api/v1/models")
    free = model_routing.catalogue(data["data"])
    asker = Asker([*groq_models(os.getenv("GROQ_API_KEY")), *free], free.params, free.thinking, out)
    plans, course = {}, []

    def plan(order, count, kind, goals=True):
        model, found = asker.ask(order, request([x[0] for x in course], count, goals), kind, lambda t: lessons(t, count))
        if found:
            plans[kind] = {"by": model, "done": len(course), "lessons": found}
        return model, found or []

    with ThreadPoolExecutor(3) as pool:
        first = [x[1] for x in pool.map(lambda k: plan(START[k], 5, f"start {k + 1}"), range(3))]
    course += next((x for x in first if x), [])
    for order, count, kind, goals in ((LATER, 5, "after 5", True), (LATER[1:] + LATER[:1], 10, "fill to 20", False), (LATER[2:] + LATER[:2], 5, "after 20", True),
                                      (LATER[3:] + LATER[:3], 35, "fill to 60", False), (LATER, 5, "after 60", True)):
        course += plan(order, count, kind, goals)[1]
    planted = plans.get("after 60", {}).get("lessons") or []
    begun = next((k for k in ("start 1", "start 2", "start 3") if k in plans), None)
    checks = [(k, i) for k, i in ((begun, 2), ("after 5", 4), ("after 20", 1)) if k in plans]

    def check(kind, place):
        p = plans[kind]
        mixed = [list(x) for x in p["lessons"]]
        mixed[place - 1] = planted[place - 1]
        done = [x[0] for x in course[: p["done"]]]
        order = [x for x in CHECK if x not in p["by"]]
        order = order[checks.index((kind, place)) :] + order[: checks.index((kind, place))]
        by, said = asker.ask(order, question(done, mixed), f"check {kind}", verdicts)
        if said:
            print("   planted in", kind, "at", place, planted[place - 1][0], "| said", said, "by", by, flush=True)
    with ThreadPoolExecutor(3) as pool:
        list(pool.map(lambda x: check(*x), checks if planted else ()))
    out.write_text(json.dumps({"requests": asker.log, "plans": plans, "course": course}, ensure_ascii=False, indent=1))
    for kind, p in plans.items():
        print(f"\n{kind}, {p['done']} lessons done, by {p['by']}")
        for x in p["lessons"]:
            print("  ", " | ".join(x))


if __name__ == "__main__":
    if sys.argv[1:2] == ["go"] and len(sys.argv) == 3:
        run(Path(sys.argv[2]))
    else:
        print(request([], 5), "\n\n" + request(["(earlier titles)"] * 5, 5), "\n\n" + question(["(earlier titles)"], [["(title)"]] * 5))
