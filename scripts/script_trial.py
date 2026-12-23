"""Write one trial script with the real free models and print it.

Uses the production writer, checks and reviewer. Nothing is stored, voiced or
published, and the database is never contacted. Only OpenRouter routes with a zero
price are used. They share the factory's daily free allowance, so --calls caps it.

    OPENROUTER_API_KEY=... python scripts/script_trial.py --calls 12
"""

import argparse
import json
import os
import sys
import urllib.error
import urllib.request
from copy import deepcopy
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from acl_factory import agents, art, course_engine, free_routes, gateway, memory, model_routing, staged

HOST = "https://openrouter.ai"


class Job:
    n = 1

    def __init__(self):
        self.state = {"work152": [], "performance": [], "step16": True, "gate": {"policy": 161}}

    def mark(self, stage):
        print("  stage", stage, flush=True)

    def call(self, op, number, value, event):
        self.state["work152"] = [deepcopy(value)]
        if event:
            self.state["performance"].append(event)
            print("  ", event.get("role"), event.get("model"), event.get("code"), event.get("error_codes") or "", flush=True)
        return {"saved": True}


def fetch(path, token=None, body=None):
    headers = {"Accept": "application/json", "Content-Type": "application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    request = urllib.request.Request(HOST + path, json.dumps(body).encode() if body else None, headers)
    try:
        with urllib.request.urlopen(request, timeout=90) as r:
            return r.status, json.loads(r.read(4000000)), r.headers
    except urllib.error.HTTPError as e:
        try:
            detail = json.loads(e.read(16384))
        except ValueError:
            detail = {}
        # The production gateway adapts to these categories.
        note = {"category": gateway.rejection(detail)}
        if e.code == 429:
            note.update(scope=gateway.scope429(detail), signals=free_routes.rate(detail, e.headers))
        return e.code, note, e.headers


def record(body, history):
    """What a released lesson would add to the course, so the next trial can build on it."""
    plan, review = course_engine.prepare(history, memory.index(history))
    unit = agents.parse(json.dumps(body), review, plan | {"policy": 152})
    return {"record": {"introduced": [[w.hanzi, w.pinyin, w.gloss] for w in unit.words],
                       "review": [r.hanzi for r in review], "active": [w.hanzi for w in unit.words],
                       "topic": unit.scene, "course": course_engine.evidence(unit, plan)}}


def usable(models, busy):
    left = model_routing.Catalogue(m for m in models if m not in busy)
    left.params = getattr(models, "params", {})
    left.thinking = getattr(models, "thinking", {})
    left.review_only = getattr(models, "review_only", set())
    return left


def trial(calls, send, free_ids, log=None, history=()):
    job, used, busy = Job(), 0, set()
    history = list(history)
    job.n = len(history) + 1
    known = memory.index(history)

    def transport(host, path, token, body):
        nonlocal used
        if host != "openrouter.ai" or body["provider"]["max_price"] != {"prompt": 0, "completion": 0}:
            raise ValueError("free routes only")
        if used >= calls:
            raise gateway.Denied("run_budget")
        used += 1
        answer = send(path, token, body)
        if answer[0] == 429:
            busy.add(body["model"])  # production waits minutes, the trial moves on
        if log:
            with open(log, "a") as f:
                f.write(json.dumps([body, answer[:2]], ensure_ascii=False) + "\n")
        return answer

    def prepare(api, pool, routes):
        api.smart, api.probes = True, {}
        return [r for r in pool if r == model_routing.OR]

    free_routes.prepare = prepare
    art.register = lambda unit: None  # stroke drawings exist only in the production image
    while used < calls:
        before = used
        api = gateway.Budget(transport)
        api.job, api.version, api.history, api.verified, api.correction = job, "trial", known, history, None
        plan, review = course_engine.prepare(history, known)
        api.course_plan = plan | {"policy": 152}
        api.resources = {"openrouter": {"ready": True, "used": used, "cap": calls}}
        api.free_ids = usable(free_ids, busy)
        try:
            agents.generate(job.n, api, review)
            return job, used, True
        except (ValueError, gateway.Denied) as exc:
            print("  pause:", type(exc).__name__, exc, flush=True)
            if job.state["work152"]:
                job.state["work152"][0]["data"].pop("retry_at", None)
                data = job.state["work152"][0]["data"]
                job.state["work152"][0]["hash"] = staged.digest(data)
        if used == before:
            break
    return job, used, False


# The reading is certain. The factory reads the last four wrong or cannot decide, so a model
# that only repeats the usual reading fails here.
KNOWN = [
    ("头发很长", "Her hair is long.", 3, "cháng"), ("我还没吃", "I have not eaten yet.", 1, "hái"),
    ("老师得工作", "The teacher has to work.", 2, "děi"), ("他是好学生", "He is a good student.", 2, "hǎo"),
    ("他飞快地跑", "He runs very fast.", 3, "de"), ("他高兴得跳", "He is so happy that he jumps.", 3, "de"),
    ("请把音量调小", "Please turn the volume down.", 4, "tiáo"), ("他在家看孩子", "He looks after the children at home.", 3, "kān"),
]


def readings_check(send, model):
    """One request: how well does a free model choose between readings?"""
    from acl_factory import readings, repair, script_review

    rows = [[f"{z[:i]}[{z[i]}]{z[i + 1 :]}", en, sorted({*readings.choices(z[i]), right})] for z, en, i, right in KNOWN]
    body = {"model": model, "messages": [{"role": "user", "content": script_review.VOICE + repair.compact(rows)}],
            "max_tokens": 2000, "provider": {"max_price": {"prompt": 0, "completion": 0}}}
    answer = send("/api/v1/chat/completions", os.environ["OPENROUTER_API_KEY"], body)
    if answer[0] != 200:
        return None, answer[1]
    said = repair.decode(answer[1]["choices"][0]["message"]["content"]).get("read")
    if not isinstance(said, list) or len(said) != len(KNOWN):
        return None, said
    return sum(a == k[3] for a, k in zip(said, KNOWN)), [[k[0], k[3], a] for a, k in zip(said, KNOWN)]


def show(job, used, passed):
    data = job.state["work152"][0]["data"] if job.state["work152"] else {}
    body = data.get("body", {})
    marks = data.get("marks", {})
    print("\nREVIEWER PASSED" if passed else "\nNOT FINISHED", "calls", used)
    print("Title:", body.get("scene"))
    print("Words:", "; ".join(f"{z} {e}" for z, e in body.get("words", [])))
    rows = body.get("dialogs") or data.get("pending", {}).get("dialogs", {}).get("dialogs", [])
    for i, row in enumerate(rows):
        if i % 4 == 0:
            print("Dialogue", i // 4 + 1)
        if row:
            print("  ", "AB"[i % 2] + ":", marks.get(row[0], row[0]), "|", row[1])
    print("Grammar:", body.get("grammar"))
    for z, e in body.get("examples", []):
        print("  ", marks.get(z, z), "|", e)
    print("Homework:", body.get("homework"))
    print("Models:", data.get("owners"), "reviewer", data.get("reviewer"))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--calls", type=int, default=12, choices=range(5, 21), metavar="5-20")
    parser.add_argument("--course", help="JSON file with passed trial lessons, the next one is added to it")
    parser.add_argument("--log", help="append requests and raw answers to this file")
    parser.add_argument("--readings", metavar="MODEL", help="only ask this free model for eight known readings, one request")
    args = parser.parse_args()
    if not os.getenv("OPENROUTER_API_KEY"):
        raise SystemExit("OPENROUTER_API_KEY is required")
    status, models, _ = fetch("/api/v1/models")
    free = model_routing.catalogue(models.get("data", []))
    if status != 200 or not free:
        raise SystemExit(f"model list {status}")
    if args.readings:
        if args.readings not in free:
            raise SystemExit("not a free model: " + args.readings)
        right, rows = readings_check(fetch, args.readings)
        print("right", right, "of", len(KNOWN))
        print(json.dumps(rows, ensure_ascii=False))
        return
    course = Path(args.course) if args.course else None
    history = json.loads(course.read_text()) if course and course.exists() else []
    job, used, passed = trial(args.calls, fetch, free, args.log, history)
    show(job, used, passed)
    if passed and course:
        history.append(record(job.state["work152"][0]["data"]["body"], history))
        course.write_text(json.dumps(history, ensure_ascii=False))


if __name__ == "__main__":
    main()
