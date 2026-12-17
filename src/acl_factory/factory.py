"""One scheduled integration cycle. No uploads, billing changes or public drafts."""
import base64
from datetime import datetime
import os
from pathlib import Path
import sys
import tempfile
from zoneinfo import ZoneInfo

from . import team
from .cloud import Remote, StorageError
from .queue_db import Queue
from .quota import Ledger, Denied
from .gateway import Budget
from .roles import REGISTRY, ORDER, execute
from .support import LessonTools


def cycle(queue, ledger, sync, day, *, pause=False, research=False, budget=None, package=None):
    fresh = queue.enqueue(day)
    job = queue.claim()
    if not job:
        if fresh or queue.summary()["quarantined"]:
            sync()
        print("IDLE", queue.summary())
        if queue.summary()["quarantined"]:
            raise Denied("inspection_required")
        return
    token = job["token"]
    sync()
    current = queue.state(token)
    if tuple(current) != ORDER[:len(current)]:
        raise Denied("checkpoint_version")
    print("CLAIM", job["day"], "attempt", job["attempt"], "restored", len(current), flush=True)
    context = {"day":job["day"], "history":queue.history(), "attempt":job["attempt"],
               "quota":{k:v["calls"] for k,v in ledger.summary().items()}, "research":[], "source":""}
    state = {"context":context, **current}

    def save(role, output):
        queue.save(token, role, output)
        state[role] = output

    def advance(stop):
        for role in ORDER:
            if role == stop:
                break
            if role not in state:
                if role in team.ROLES:
                    raise Denied("missing_actor")
                save(role, execute(role, state))

    def before(role):
        advance(role)
        if role == "teacher":
            return " Topic: " + state["strategy"]["topic"]
        if role == "writer":
            return " Include unaided recall before revealing each answer."
        if role == "reviewer" and job["attempt"] > 1:
            return (" Repeat the tone check carefully. The first e must have a grave accent. "
                    "The second e has NO accent. Do not include 汉字, punctuation or a gloss in correction.")
        return ""

    def after(role, result):
        save(role, execute(role, {**state, role:result}))
        sync()
        return pause and role == "teacher"

    try:
        if research and "research" not in state:
            tools = LessonTools(ledger)
            context.update(research=tools.research(), source=tools.dictionary())
        team.run(package or team.ROOT / "ruflo/node_modules/@claude-flow/cli",
                 budget or Budget(ledger=ledger), registry=REGISTRY, initial=current,
                 before=before, after=after)
        if pause and "teacher" not in current:
            queue.handoff(token)
            sync()
            print("HANDOFF", len(state)-1, flush=True)
            return
        advance(None)
        if not state["qa"]["passed"] or state["publisher"]["publish"] is not False:
            raise Denied("unsafe_pilot")
        queue.finish(token)
    except StorageError:
        raise
    except Exception as exc:
        reason = str(exc) if isinstance(exc, Denied) else "internal"
        status = queue.fail(token, reason)
        sync()
        print("RETRY_STATUS", status)
        raise
    sync()
    print("CYCLE PASS", len(state)-1, "roles", "publication disabled", queue.summary())


def main():
    if os.getenv("GITHUB_REF") != "refs/heads/main" or os.getenv("GITHUB_ACTIONS") != "true":
        raise Denied("cloud_only")
    mode = os.getenv("MODE") or "daily"
    if mode not in {"daily","initialize","status","retry","research"}:
        raise Denied("mode")
    today = datetime.now(ZoneInfo("America/New_York")).date().isoformat()
    with tempfile.TemporaryDirectory() as work:
        path = Path(work) / "state.sqlite"
        remote = Remote(path,base64.b64decode(os.environ["FACTORY_STATE_KEY"].strip(),validate=True))
        remote.restore(bootstrap=mode=="initialize")
        queue = Queue(path)
        ledger = Ledger(path,remote.checkpoint)
        print("QUEUE",queue.summary(),"USAGE",{k:v["calls"] for k,v in ledger.summary().items()},flush=True)
        if mode == "status":
            return
        if mode == "retry":
            if not queue.retry(os.environ["RETRY_DAY"]):
                raise Denied("not_quarantined")
            remote.checkpoint()
        cycle(queue,ledger,remote.checkpoint,today,pause=mode=="initialize",research=mode=="research")


if __name__ == "__main__":
    try:
        main()
    except (Denied, StorageError) as exc:
        sys.exit("STOP " + str(exc))
    except Exception as exc:
        sys.exit("STOP " + type(exc).__name__)
