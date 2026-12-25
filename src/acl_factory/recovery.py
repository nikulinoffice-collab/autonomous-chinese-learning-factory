"""One private course, one fenced writer. Nothing here invokes an AI service."""

import base64
import io
import json
import tempfile
import zipfile
from contextvars import ContextVar
from hashlib import sha256
from pathlib import Path

from .pathway import lesson_at
from .starter import WORDS

current = ContextVar("production", default=None)
BASE = {"lesson.mp4", "lesson.srt", "cover.png", "review.json", "run.json"}
FILES = BASE | {
    "motion.json",
    "ARPHICPL.TXT",
    "teaching.json",
    "audio-qa.json",
    "roles.json",
    "script.json",
}
CHUNK = 1000000


def digest(data):
    return sha256(data).hexdigest()


def where(exc):
    """Innermost project line of an error. Messages may hold external text, so omit them."""
    place = "unknown"
    trace = exc.__traceback__
    while trace:
        path = Path(trace.tb_frame.f_code.co_filename)
        if path.parent == Path(__file__).parent:
            place = f"{path.name}:{trace.tb_lineno}"
        trace = trace.tb_next
    return place


def legacy_reading(phrase):
    """Keep the original neutral tones, deriving only syllable boundaries."""
    from .agents import reading
    from .tones import MARKS

    if len(phrase.pinyin.split()) == len(phrase.hanzi):
        return " ".join(phrase.pinyin.split())
    plain = str.maketrans("".join(MARKS), "aeiouü" * 4)
    compact = "".join(phrase.pinyin.split())
    parts = reading(phrase.hanzi).split()
    if compact.translate(plain) != "".join(parts).translate(plain):
        raise ValueError("ambiguous legacy reading")
    result = []
    for part in parts:
        result.append(compact[: len(part)])
        compact = compact[len(part) :]
    return " ".join(result)


def validate(blob, n, legacy=False):
    if not 0 < len(blob) <= 16000000:
        raise ValueError("archive size")
    with zipfile.ZipFile(io.BytesIO(blob)) as z:
        names = z.namelist()
        if (
            len(names) != len(set(names))
            or set(names) != (BASE if legacy else FILES)
            or sum(i.file_size for i in z.infolist()) > 18000000
            or any(i.file_size <= 0 for i in z.infolist())
            or z.testzip()
        ):
            raise ValueError("package members")
        run = json.loads(z.read("run.json"))
        meta = json.loads(z.read("review.json"))
        lesson = lesson_at(n)
        if (
            run["number"] != n
            or run["publication"] is not False
            or meta["lesson"] != lesson.lesson_id
            or meta["sha256"] != digest(z.read("lesson.mp4"))
            or meta["status"] != "needs_approval"
        ):
            raise ValueError("package identity")
        if legacy:
            if n != 1 or meta["voice"] == "directed":
                raise ValueError("legacy")
            return {
                "introduced": [
                    [
                        p.hanzi,
                        legacy_reading(p),
                        p.gloss,
                    ]
                    for p in lesson.phrases
                ],
                "active": [],
                "review": [],
            }
        from .timing import LEAST, MOST

        t = json.loads(z.read("teaching.json"))
        targets = t.get("targets", t["introduced"])
        if (
            run.get("format") != 12
            or meta["speakers"] != ["orpheus", "luna", "zm_yunxi"]
            or t["lesson"] != n
            or (not t.get("course") and t["topic"] != lesson.topic)
            or not LEAST <= 10 * t["seconds"] <= MOST
            or len(targets) not in WORDS
            or len({x[0] for x in targets}) != len(targets)
        ):
            raise ValueError("teaching identity")
        if "targets" in t and (
            not {x[0] for x in t["introduced"]} <= {x[0] for x in targets}
            or t.get("course", {}).get("kind") not in ("practice", "assessment")
        ):
            raise ValueError("teaching identity")
        record = {k: t[k] for k in ("introduced", "review", "active", "contextual")}
        if t.get("course"):
            from .course_engine import target

            plan = t["course"]
            if (
                not plan.get("reviewed")
                or any(plan.get(k) != v for k, v in target(plan["step"]).items())
                or t["topic"] != json.loads(z.read("roles.json"))["writer"]["story"]
            ):
                raise ValueError("teaching identity")
            record["course"] = plan
            if plan["kind"] != "learn":
                if set(plan["focus"]) != {x[0] for x in targets}:
                    raise ValueError("review targets")
                fresh = {x[0] for x in record["introduced"]}
                record["review"] = record["review"] + [z for z in plan["focus"] if z not in fresh]
        if run.get("release") == 13:
            roles = json.loads(z.read("roles.json"))
            audio = json.loads(z.read("audio-qa.json"))
            motion = json.loads(z.read("motion.json"))
            from .script_qa import dense

            if not (
                motion.get("handwriting_checked")
                and motion["frames"] >= 800
                and motion["resolution"] in ([1280, 720], [1920, 1080])
                and t["turns"] == audio["turns"] >= 20
                and audio["minimum_envelope_correlation"] >= 0.92
                and t["dialogues"] == 2
                and t["examples"] == 10
                and dense(t)
            ):
                raise ValueError("release evidence")
            if not all(roles["qa"].values()) or not roles["reviewer"]["decisions"][
                -1
            ].startswith("reviewed by "):
                raise ValueError("unapproved archive")
            record.update(
                {
                    k: t[k]
                    for k in (
                        "topic",
                        "turns",
                        "quiz",
                        "dialogues",
                        "examples",
                        "english_characters",
                        "seconds",
                        "first_mandarin",
                    )
                }
            )
            record.update(
                models=roles["reviewer"]["decisions"],
                duration=run["elapsed"],
                voices=meta["speakers"],
            )
        return record


def request(store, op, **kw):
    return json.loads(
        store.request("POST", "job", json.dumps(dict(op=op, **kw)).encode())
    )


def reconcile_retired(items, history, retired):
    if not retired:
        return items
    from datetime import date

    expected = {
        f"{n:02}.zip": date.fromisoformat(history[n - 1]["day"])
        for n in retired
        if type(n) is int and 1 < n <= len(history)
    }
    if len(expected) != len(retired) or any(name in expected for name, _ in items):
        raise ValueError("archive sequence")
    return sorted([*items, *expected.items()], key=lambda item: int(item[0][:-4]))


class Job:
    def __init__(self, store, state):
        self.store = store
        self.state = state
        self.history = state["history"]
        self.n = len(self.history) + 1
        self.stage = "reconcile"
        self.watch = None
        self.keys = set(state["keys"])

    def call(self, op, **kw):
        return request(self.store, op, token=self.state["token"], **kw)

    def mark(self, stage):
        self.stage = stage
        self.call("stage", value=stage)
        if self.watch:
            self.watch.advance()

    def progress(self, done, total):
        if self.watch:
            self.watch.advance(done, total)
            self.watch.beat()

    def save(self, key, data):
        self.call("part", key=key, data=digest(data) + base64.b64encode(data).decode())
        self.keys.add(key)

    def load(self, key):
        if key not in self.keys:
            return None
        raw = self.call("get", key=key)["data"]
        data = base64.b64decode(raw[64:], validate=True)
        if digest(data) != raw[:64]:
            raise ValueError("checkpoint checksum")
        return data

    def read(self, n):
        return self.store.request("GET", f"authenticated/mandarin-private/{n:02}.zip")

    def preview(self, n, expected):
        try:
            blob = self.read(n)
            if digest(blob) != expected:
                raise ValueError("preview source")
            with (
                tempfile.TemporaryDirectory() as path,
                zipfile.ZipFile(io.BytesIO(blob)) as z,
            ):
                z.extract("lesson.mp4", Path(path) / "lesson")
                self.store.preview(Path(path), n, "daily")
            self.call("preview", number=n)
        except Exception as exc:  # noqa: BLE001 - retain recovery state on worker errors
            print("preview queued", n, type(exc).__name__, flush=True)

    def run(self, make):
        items = reconcile_retired(
            self.store.history(), self.history, self.state.get("retired", [])
        )
        n = self.n
        if not len(self.history) <= len(items) <= n:
            raise ValueError("missing or extra archive")
        for i, (name, day) in enumerate(items, 1):
            if name != f"{i:02}.zip" or (
                i < n and self.history[i - 1]["day"] != str(day)
            ):
                raise ValueError("archive sequence")
        for i in self.state["previews"]:
            self.preview(i, self.history[i - 1]["sha"])
        pending = self.state["pending"]
        if (
            not pending
            and len(items) < n
            and not self.state.get("gate", {}).get("capacity", True)
        ):
            return "idle"
        if len(items) == n:
            data = self.read(n)
            if not pending and n != 1:
                raise ValueError("unregistered archive")
        else:
            if (
                items
                and str(items[-1][1]) >= self.state["day"]
                and not self.state.get("buffer")
            ):
                return "idle"
            if make is None:
                return "idle"
            if pending:
                data = b"".join(
                    self.load(k) for k in sorted(self.keys) if k.startswith("zip-")
                )
                if digest(data) != pending:
                    raise ValueError("staged ZIP")
            else:
                self.mark("script")
                with tempfile.TemporaryDirectory() as root:
                    data = make(Path(root), n)
                validate(data, n)
                self.mark("staging")
                for i in range(0, len(data), CHUNK):
                    self.save(f"zip-{i // CHUNK:02}", data[i : i + CHUNK])
                pending = digest(data)
                self.call("pending", sha=pending)
            self.mark("upload")
            self.store.lease = self.state["token"]
            self.store.put(f"{n:02}.zip", data)
        if pending and digest(data) != pending:
            raise ValueError("readback")
        record = validate(data, n, legacy=not pending)
        backup = None
        if pending and "models" in record:
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                backup = {
                    name: z.read(name).decode()
                    for name in (
                        "script.json",
                        "teaching.json",
                        "lesson.srt",
                        "review.json",
                        "roles.json",
                        "run.json",
                    )
                }
            backup["standard"] = Path(__file__).with_name("standard.json").read_text()
            from .memory import index, select

            selected = select(n, index(self.history))
            if record.get("course"):
                from .course_engine import SENTENCES, prepare, progression

                progression([*self.history, {"record": record}])

                draft = self.state.get("draft") or {}
                expected, selected = prepare(self.history, index(self.history))
                if "plan" in draft:
                    # An update may plan this lesson differently. It was made with its own plan.
                    expected = {k: v for k, v in draft["plan"].items() if k not in ("policy", *SENTENCES)}
                if "review" in draft:
                    from .curriculum import Phrase

                    selected = [Phrase(*x) for x in draft["review"]]
                if any(record["course"].get(k) != v for k, v in expected.items()):
                    raise ValueError("curriculum prerequisite")
            backup["selected"] = [[p.hanzi, p.pinyin, p.gloss] for p in selected]
            backup["checksum"] = digest(json.dumps(backup, sort_keys=True).encode())
        self.call("verify", number=n, sha=digest(data), record=record, backup=backup)
        if pending:
            self.preview(n, pending)
        return f"verified {n}"


def bootstrap(store):
    # A startup probe must not replace an expired lease required by retry_script.
    if request(store, "status").get("verified",0)>0:
        return "ready"
    state = request(store, "claim")
    if state.get("busy"):
        return "busy"
    job = Job(store, state)
    try:
        if job.n == 1 and not state["pending"] and store.history():
            return job.run(None)
        return "ready"
    except Exception as exc:
        job.mark("failed/bootstrap/" + type(exc).__name__)
        raise
    finally:
        job.call("release")


def process(store, make):
    # Bootstrap the single pinned legacy package before scheduling today's work.
    for _ in range(2):
        state = request(store, "claim", protocol=17)
        if state.get("busy"):
            return "busy"
        job = Job(store, state)
        token = current.set(job)
        try:
            if state.get("lease17"):
                from .watchdog import Watchdog

                job.watch = Watchdog(job)
                job.watch.beat()
                job.watch.thread.start()
            result = job.run(make)
        except Exception as exc:
            reason = (
                str(exc)
                if str(exc)
                in (
                    "review capacity",
                    "AI script invalid",
                    "budget",
                    "quota",
                    "credentials",
                    "stale approval",
                    "readback",
                    "staged ZIP",
                    "archive sequence",
                    "package members",
                )
                else type(exc).__name__
            )
            print("lesson", job.n, "stopped", job.stage, reason, where(exc), flush=True)
            job.mark("failed/" + job.stage + "/" + reason)
            raise
        finally:
            if job.watch:
                job.watch.close()
            current.reset(token)
            job.call("release")
        if result != "verified 1" or job.stage != "reconcile":
            return result
    return result
