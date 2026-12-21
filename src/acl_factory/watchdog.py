"""Short renewable DB lease and independent wall-clock guard for one Render worker."""

import os
import threading
import time
from pathlib import Path

DEADLINES = {
    "yunxi": 900,
    "aura": 780,
    "render": 2400,
    "media_check": 720,
    "staging": 600,
    "upload": 360,
}


def memory_mib():
    try:
        return int(Path("/sys/fs/cgroup/memory.current").read_text()) // 1048576
    except (OSError, ValueError):
        return None


class Watchdog:
    def __init__(self, job, terminate=os._exit):
        self.job = job
        self.terminate = terminate
        self.done = threading.Event()
        self.start = self.changed = self.last = time.monotonic()
        self.progress = (0, 0)
        self.thread = threading.Thread(target=self.monitor, daemon=True)

    def advance(self, done=0, total=0):
        self.changed = time.monotonic()
        self.progress = (done, total)

    def beat(self):
        started = time.monotonic()
        result = self.job.call(
            "heartbeat17",
            done=self.progress[0],
            total=self.progress[1],
            memory=memory_mib(),
        )
        if result.get("renewed") is not True:
            raise RuntimeError("lease lost")
        self.last = started

    def expired(self, now):
        return (
            now - self.last >= 120
            or now - self.start >= 4500
            or now - self.changed >= DEADLINES.get(self.job.stage, 600)
        )

    def monitor(self):
        while not self.done.wait(25):
            if self.expired(time.monotonic()):
                break
            try:
                self.beat()
            except Exception as exc:  # noqa: BLE001 - watchdog must fence even malformed replies
                if str(exc) in ("storage 409", "lease lost"):
                    break
                print("MM17 heartbeat unavailable", type(exc).__name__, flush=True)
        if not self.done.is_set():
            # A blocked native call cannot be cancelled by raising in this thread.
            print("MM17 worker fenced", self.job.stage, flush=True)
            self.terminate(75)

    def close(self):
        self.done.set()
        if self.thread.is_alive():
            self.thread.join(16)
