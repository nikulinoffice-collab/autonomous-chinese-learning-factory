"""Write one trial script with the real free models and print it.

Uses the production writer, checks and reviewer. Nothing is stored, voiced or
published, and the database is never contacted. OpenRouter routes with a zero price
are used, and with GROQ_API_KEY the three Groq models of the factory too. The Groq key
must belong to a free account. Groq names no price, but its limits show a paid one,
and then the trial leaves Groq after the first answer. Both share the
factory's daily free allowance, so --calls caps the two together.
Every request counts, also a refused one. With --state an unfinished lesson is kept
in a file and the next trial goes on from there.

    OPENROUTER_API_KEY=... GROQ_API_KEY=... python scripts/script_trial.py --calls 12 --state lesson.json
"""

import argparse
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from copy import deepcopy
from pathlib import Path
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from acl_factory import agents, art, course_engine, free_routes, gateway, lesson_budget, memory, model_routing, staged

HOST = "https://openrouter.ai"
GROQ_HOST = "https://api.groq.com"
GROQ_MODELS = (*free_routes.REVIEWERS, free_routes.GROQ)
FREE = {"x-ratelimit-limit-requests": 20000, "x-ratelimit-limit-tokens": 100000}  # a free account allows far less
LONG = 5500  # tokens of the longest request, a talk with time to think
MINUTE = 61  # seconds. Groq counts tokens by the minute, for each model on its own.
BUSY = 4  # models in a row that did not answer. Later they may be free again.
IDLE = 4  # answers in a row that brought nothing new. One repair cycle takes three.


class Ledger(lesson_budget.RemoteLedger):
    """Production books every request in the database. The trial counts its requests itself,
    but keeps the limit of a minute for Groq: it decides who writes the second talk."""

    def __init__(self, book):
        super().__init__()
        self.book = book  # (time, units), shared by all steps of a trial

    def request(self, **payload):
        if "status" in payload:
            return "ok"
        if payload["name"] == "groq":
            self.book[:] = [x for x in self.book if x[0] > time.time() - MINUTE]
            if sum(units for _, units in self.book) + payload["units"] > 8000:
                return "quota"
            self.book.append((time.time(), payload["units"]))
        return str(uuid4())


class Job:
    n = 1
    file = None

    def __init__(self):
        self.state = {"work152": [], "performance": [], "step16": True, "gate": {"policy": 161, "room": model_routing.ROOM}}  # as after migration room_to_think

    def mark(self, stage):
        print("  stage", stage, flush=True)

    def call(self, op, number, value, event):
        self.state["work152"] = [deepcopy(value)]
        if event:
            self.state["performance"].append(event)
            print("  ", event.get("role"), event.get("model"), event.get("code"), event.get("error_codes") or "", flush=True)
        if self.file:
            self.keep()
        return {"saved": True}

    def keep(self):
        """After every step, so that a broken trial loses nothing."""
        part = self.file.with_name(self.file.name + ".part")
        kept = {"trial": self.n, "course": self.course, **{k: self.state[k] for k in ("work152", "performance")}}
        part.write_text(json.dumps(kept, ensure_ascii=False))
        part.replace(self.file)

    def resume(self, file, history):
        """Go on with the lesson in this file. It must belong to the same course."""
        self.file, self.course = Path(file), staged.digest(history)
        if not self.file.exists():
            return
        try:
            kept = json.loads(self.file.read_text())
            same = (kept["trial"], kept["course"]) == (self.n, self.course)
            self.state.update(work152=kept["work152"], performance=kept["performance"])
        except (ValueError, KeyError, TypeError):
            raise SystemExit(f"{file} is not an unfinished trial lesson") from None
        if not same:
            raise SystemExit(f"{file} holds a lesson of another course")
        self.awake()
        print("  going on with the lesson in", file, flush=True)

    def data(self):
        return self.state["work152"][0]["data"] if self.state["work152"] else {}

    def awake(self):
        """Production waits for a later time. The trial was started by a person."""
        if self.state["work152"]:
            self.data().pop("retry_at", None)
            self.state["work152"][0]["hash"] = staged.digest(self.data())


def fetch(path, token=None, body=None):
    # Groq turns the default name of Python away.
    headers = {"Accept": "application/json", "Content-Type": "application/json", "User-Agent": "script-trial/1.0"}
    groq = path.startswith("/openai/")
    if token:
        headers["Authorization"] = "Bearer " + token
    request = urllib.request.Request((GROQ_HOST if groq else HOST) + path, json.dumps(body).encode() if body else None, headers)
    try:
        with urllib.request.urlopen(request, timeout=40) as r:
            return r.status, json.loads(r.read(4000000)), r.headers
    except urllib.error.HTTPError as e:
        try:
            detail = json.loads(e.read(16384))
        except ValueError:
            detail = {}
        # The production gateway adapts to these categories.
        note = {"category": gateway.rejection(detail)}
        if groq:
            error = detail.get("error") if isinstance(detail, dict) else None
            note = {"error": {"message": str(error.get("message", ""))[:300]}} if isinstance(error, dict) else {}
        elif e.code == 429:
            note.update(scope=gateway.scope429(detail), signals=free_routes.rate(detail, e.headers))
        return e.code, note, e.headers


def record(body, history):
    """What a released lesson would add to the course, so the next trial can build on it."""
    known = memory.index(history)
    plan, review = course_engine.prepare(history, known)
    if plan["kind"] != "learn":
        review = course_engine.select_due(len(history) + 1, known, 7, {z for z, _ in body["words"]})
    unit = agents.parse(json.dumps(body), review, plan | {"policy": 152})
    fresh = unit.words if plan["kind"] == "learn" else ()  # a repetition brings no new words
    return {"record": {"introduced": [[w.hanzi, w.pinyin, w.gloss] for w in fresh],
                       "review": [r.hanzi for r in review], "active": [w.hanzi for w in unit.words],
                       "topic": unit.scene, "course": course_engine.evidence(unit, unit.plan)}}


def usable(models, busy):
    left = model_routing.Catalogue(m for m in models if m not in busy)
    left.params = getattr(models, "params", {})
    left.thinking = getattr(models, "thinking", {})
    # Their thinking uses up a short answer. In the factory they are the last resort as writers.
    left.review_only = {*getattr(models, "review_only", ()), *left.thinking}
    return left


def groq_models(token):
    """The models of the factory that this Groq account may use now. This costs no request."""
    status, data, _ = fetch("/openai/v1/models", token)
    if status != 200:
        print("  groq is left out, its model list answered", status, flush=True)
        return []
    active = {x.get("id") for x in data.get("data", []) if isinstance(x, dict) and x.get("active", True) is True}
    return [m for m in GROQ_MODELS if m in active]


def trial(calls, send, free_ids, log=None, history=(), state=None, thrifty=False, groq=()):
    job, used, busy, silent, rest, paused, pause, book, rested = Job(), 0, set(), 0, {}, None, 0, [], None
    history, groq = list(history), list(groq)
    job.n = len(history) + 1
    known = memory.index(history)
    if state:
        job.resume(state, history)
    idle = job.data().get("stalled", 0)

    def pointless():
        """Why the next request would probably be wasted, or None."""
        nonlocal idle
        now = job.data().get("stalled", 0)
        idle = min(idle, now)  # what an earlier trial left does not count
        if silent >= BUSY:
            return f"{silent} models in a row did not answer"
        if now - idle >= IDLE:
            return f"{now - idle} answers in a row brought nothing new"
        return None

    def transport(host, path, token, body):
        nonlocal used, silent, pause
        model = body["model"]
        if host == "api.groq.com":
            if model not in GROQ_MODELS:
                raise ValueError("free routes only")
            if model not in groq:
                raise gateway.Denied("disabled")
        elif host != "openrouter.ai" or body["provider"]["max_price"] != {"prompt": 0, "completion": 0}:
            raise ValueError("free routes only")
        if used >= calls:
            raise gateway.Denied("run_budget")
        if thrifty and pointless():
            raise gateway.Denied("run_budget")
        if rest.get(model, 0) > time.time():
            print("  waiting a minute for", model, flush=True)
            time.sleep(min(MINUTE, rest[model] - time.time()))
        used += 1
        silent += 1  # also when the connection breaks
        answer = send(path, token, body)
        silent = 0 if answer[0] == 200 else silent
        if answer[0] == 429:
            busy.add(model)  # production waits minutes, the trial moves on
            named = {k.lower(): v for k, v in answer[2].items()}.get("retry-after", "") if len(answer) > 2 else ""
            pause = float(named) + 1 if re.fullmatch(r"\d{1,6}(?:\.\d+)?", str(named)) else 0
        if host == "api.groq.com":
            heads = {k.lower(): int(v) for k, v in answer[2].items() if str(v).isdigit()} if len(answer) > 2 else {}
            if heads.get("x-ratelimit-remaining-tokens", LONG) < LONG:
                rest[model] = time.time() + MINUTE
            if any(heads.get(k, 0) > most for k, most in FREE.items()):
                print("  groq is left out, these limits belong to a paid account", flush=True)
                groq.clear()
        if log:
            with open(log, "a") as f:
                f.write(json.dumps([body, answer[:2]], ensure_ascii=False) + "\n")
        return answer

    def prepare(api, pool, routes):
        api.smart = True
        api.probes = {"groq": {"status": 200, "listed": free_routes.GROQ in groq, "reviewers": list(groq)}} if groq else {}
        return [r for r in pool if r == model_routing.OR or (r == free_routes.GROQ and groq)]

    free_routes.prepare = prepare
    art.register = lambda unit: None  # stroke drawings exist only in the production image
    while used < calls:
        before = used
        api = gateway.Budget(transport, ledger=Ledger(book) if groq else None)
        api.job, api.version, api.verified, api.correction = job, "trial", history, None
        plan, review = course_engine.prepare(history, known)
        api.history = course_engine.known(known, plan)
        api.course_plan = plan | {"policy": 152}
        api.resources = {name: {"ready": True, "enabled": True, "used": used, "cap": calls} for name in ("openrouter", "groq")}
        api.free_ids = usable(free_ids, busy)
        try:
            agents.generate(job.n, api, review)
            return job, used, True
        except (ValueError, gateway.Denied) as exc:
            print("  pause:", type(exc).__name__, exc, flush=True)
            job.awake()
        if thrifty and pointless():
            print("  stopped early:", pointless(), flush=True)
            break
        if used == before:
            # Nobody is free now. Production comes back in five minutes, the trial after
            # the time Groq names, once. A longer wait means that the day is used up.
            holds = job.data().get("route_holds", {})
            waiting = [m for m in groq if m in holds]
            if book and rested != used:
                # Groq has used up its minute and nobody else can go on. Production comes back later too.
                rested = used
                print("  waiting a minute for groq", flush=True)
                time.sleep(max(0, min(MINUTE, book[0][0] + MINUTE - time.time())))
                book.clear()
                job.awake()
                continue
            if not waiting or not 0 < pause <= MINUTE or paused == used:
                break
            paused = used
            print("  waiting for", ", ".join(waiting), flush=True)
            time.sleep(pause)
            for m in waiting:
                del holds[m]
            job.awake()
    return job, used, False


def show(job, used, passed):
    data = job.data()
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
    parser.add_argument("--state", help="JSON file that keeps an unfinished lesson, the next trial goes on with it")
    parser.add_argument("--log", help="append requests and raw answers to this file")
    args = parser.parse_args()
    if not os.getenv("OPENROUTER_API_KEY") and not os.getenv("GROQ_API_KEY"):
        raise SystemExit("OPENROUTER_API_KEY or GROQ_API_KEY is required")
    free = []
    if os.getenv("OPENROUTER_API_KEY"):
        status, models, _ = fetch("/api/v1/models")
        free = model_routing.catalogue(models.get("data", []))
        if status != 200 or not free:
            print("  openrouter is left out, its model list answered", status, flush=True)
    groq = groq_models(os.environ["GROQ_API_KEY"]) if os.getenv("GROQ_API_KEY") else []
    if not free and not groq:
        raise SystemExit("no free model can be asked now")
    print("  groq models:", ", ".join(groq) or "none", flush=True)
    course = Path(args.course) if args.course else None
    history = json.loads(course.read_text()) if course and course.exists() else []
    job, used, passed = trial(args.calls, fetch, free, args.log, history, args.state, True, groq)
    show(job, used, passed)
    if passed and course:
        history.append(record(job.state["work152"][0]["data"]["body"], history))
        course.write_text(json.dumps(history, ensure_ascii=False))
    if passed and args.state:
        Path(args.state).unlink()  # finished, the next trial writes a new lesson


if __name__ == "__main__":
    main()
