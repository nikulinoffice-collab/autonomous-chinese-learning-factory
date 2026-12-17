"""Single-file daily queue. Use a single authoritative DB on a locking filesystem.

Separate cloud copies need external serialization and durable snapshots. Leases
protect database writes, not side effects. Use day/role idempotency keys externally.
"""
from contextlib import closing, contextmanager
from datetime import date
import hashlib
import json
from pathlib import Path
import re
import secrets
import sqlite3
import time


class LeaseLost(RuntimeError):
    """The caller must stop processing this job."""


class Queue:
    LEASE = 900
    ATTEMPTS = 3

    def __init__(self, path: Path, clock=time.time):
        self.path = Path(path)
        self.clock = clock
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._transaction() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS slots (
                day TEXT PRIMARY KEY NOT NULL,
                status TEXT NOT NULL CHECK(status IN ('queued','running','completed','quarantined')),
                attempt INTEGER NOT NULL DEFAULT 0,
                ready REAL NOT NULL, token TEXT UNIQUE, expires REAL,
                CHECK((status='running') = (token IS NOT NULL)),
                CHECK((status='running') = (expires IS NOT NULL)))""")
            db.execute("""CREATE TABLE IF NOT EXISTS checkpoints (
                day TEXT NOT NULL REFERENCES slots(day), role TEXT NOT NULL,
                output TEXT NOT NULL, PRIMARY KEY(day,role))""")
            db.execute("""CREATE TABLE IF NOT EXISTS queue_events (
                id INTEGER PRIMARY KEY, day TEXT NOT NULL REFERENCES slots(day),
                at REAL NOT NULL, attempt INTEGER NOT NULL,
                event TEXT NOT NULL, detail TEXT NOT NULL)""")

    @contextmanager
    def _transaction(self):
        with closing(sqlite3.connect(self.path, timeout=15)) as db, db:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys=ON")
            db.execute("PRAGMA synchronous=FULL")
            db.execute("BEGIN IMMEDIATE")
            yield db

    def _event(self, db, day, event, detail=""):
        db.execute("""INSERT INTO queue_events(day,at,attempt,event,detail)
                      SELECT day, ?, attempt, ?, ? FROM slots WHERE day=?""",
                   (self.clock(), event, detail, day))

    def enqueue(self, day: str) -> bool:
        if date.fromisoformat(day).isoformat() != day:
            raise ValueError("Expected YYYY-MM-DD")
        with self._transaction() as db:
            added = db.execute("""INSERT INTO slots(day,status,ready) VALUES (?,'queued',?)
                                  ON CONFLICT(day) DO NOTHING""", (day, self.clock()))
            if added.rowcount:
                self._event(db, day, "enqueued")
                return True
            return False

    def claim(self):
        with self._transaction() as db:
            now = self.clock()
            expired = db.execute("SELECT * FROM slots WHERE status='running' AND expires<=?",
                                 (now,)).fetchall()
            for row in expired:
                self._release(db, row, "lease_expired", now)
            job = db.execute("""SELECT day,attempt FROM slots WHERE status='queued'
                                AND ready<=? ORDER BY day LIMIT 1""", (now,)).fetchone()
            if job is None:
                return None
            token = secrets.token_hex(24)
            db.execute("""UPDATE slots SET status='running', attempt=attempt+1,
                          token=?, expires=? WHERE day=?""", (token, now + self.LEASE, job["day"]))
            self._event(db, job["day"], "claimed")
            return {"day": job["day"], "token": token, "attempt": job["attempt"] + 1}

    def _owned(self, db, token):
        job = db.execute("SELECT * FROM slots WHERE token=? AND expires>?",
                         (token, self.clock())).fetchone()
        if job is None:
            raise LeaseLost("Inactive or expired job lease")
        return job

    def state(self, token):
        with self._transaction() as db:
            day = self._owned(db, token)["day"]
            return {role: json.loads(output) for role, output in db.execute(
                "SELECT role,output FROM checkpoints WHERE day=? ORDER BY rowid", (day,))}

    def save(self, token, role, output_dict):
        if not role or not isinstance(role, str) or not isinstance(output_dict, dict):
            raise ValueError("Invalid checkpoint")
        payload = json.dumps(output_dict, ensure_ascii=False, sort_keys=True, allow_nan=False)
        with self._transaction() as db:
            day = self._owned(db, token)["day"]
            existing = db.execute("SELECT output FROM checkpoints WHERE day=? AND role=?",
                                  (day, role)).fetchone()
            if existing:
                if existing["output"] != payload:
                    raise ValueError("Cannot overwrite a completed stage")
                return
            db.execute("INSERT INTO checkpoints VALUES(?,?,?)", (day, role, payload))
            db.execute("UPDATE slots SET expires=? WHERE day=?", (self.clock()+self.LEASE, day))
            self._event(db, day, "saved", role + ":" + hashlib.sha256(payload.encode()).hexdigest())

    def handoff(self, token):
        with self._transaction() as db:
            job = self._owned(db, token)
            db.execute("UPDATE slots SET status='queued',attempt=attempt-1,ready=0,token=NULL,expires=NULL WHERE day=?",
                       (job["day"],))
            self._event(db, job["day"], "handoff")

    def finish(self, token):
        with self._transaction() as db:
            day = self._owned(db, token)["day"]
            db.execute("UPDATE slots SET status='completed', token=NULL, expires=NULL WHERE day=?",
                       (day,))
            self._event(db, day, "completed")

    def _release(self, db, job, reason, ready):
        status = "quarantined" if job["attempt"] >= self.ATTEMPTS else "queued"
        db.execute("UPDATE slots SET status=?,ready=?,token=NULL,expires=NULL WHERE day=?",
                   (status, ready, job["day"]))
        self._event(db, job["day"], status, reason)
        return status

    def fail(self, token, reason_code):
        if not re.fullmatch(r"[a-zA-Z0-9_.:-]{1,80}", reason_code):
            reason_code = "unspecified_failure"
        with self._transaction() as db:
            job = self._owned(db, token)
            return self._release(db, job, reason_code, self.clock()+60*2**(job["attempt"]-1))

    def retry(self, day):
        with self._transaction() as db:
            changed = db.execute("""UPDATE slots SET status='queued',attempt=0,ready=?
                                    WHERE day=? AND status='quarantined'""", (self.clock(), day))
            if changed.rowcount:
                self._event(db, day, "manual_retry")
                return True
            return False

    def history(self):
        with self._transaction() as db:
            return [r[0] for r in db.execute(
                "SELECT day FROM slots WHERE status='completed' ORDER BY day DESC LIMIT 14")]

    def summary(self):
        with self._transaction() as db:
            result = dict.fromkeys(("queued", "running", "completed", "quarantined"), 0)
            result.update(db.execute("SELECT status,count(*) FROM slots GROUP BY status"))
            return result
