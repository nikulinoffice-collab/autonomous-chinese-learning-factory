from __future__ import annotations

import json
from pathlib import Path
import sqlite3

from .domain import JobStatus, LessonPackage


class JobStore:
    def __init__(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.path)
        connection.row_factory = sqlite3.Row
        return connection

    def _init_schema(self) -> None:
        with self._connect() as db:
            db.execute(
                """CREATE TABLE IF NOT EXISTS jobs (
                    id TEXT PRIMARY KEY,
                    status TEXT NOT NULL,
                    payload TEXT,
                    error TEXT,
                    attempts INTEGER NOT NULL DEFAULT 0,
                    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                )"""
            )

    def get(self, job_id: str) -> dict | None:
        with self._connect() as db:
            row = db.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
        return dict(row) if row else None

    def start(self, job_id: str) -> None:
        with self._connect() as db:
            db.execute(
                """INSERT INTO jobs(id, status, attempts) VALUES (?, ?, 1)
                ON CONFLICT(id) DO UPDATE SET status=excluded.status,
                attempts=jobs.attempts+1, error=NULL, updated_at=CURRENT_TIMESTAMP""",
                (job_id, JobStatus.RUNNING),
            )

    def complete(self, package: LessonPackage) -> None:
        with self._connect() as db:
            db.execute(
                "UPDATE jobs SET status=?, payload=?, updated_at=CURRENT_TIMESTAMP WHERE id=?",
                (JobStatus.NEEDS_APPROVAL, json.dumps(package.__dict__, ensure_ascii=False), package.job_id),
            )

    def fail(self, job_id: str, error: str) -> None:
        with self._connect() as db:
            db.execute(
                "UPDATE jobs SET status=?, error=?, updated_at=CURRENT_TIMESTAMP WHERE id=?",
                (JobStatus.FAILED, error, job_id),
            )

