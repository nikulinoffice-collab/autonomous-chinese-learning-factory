from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
import sqlite3
import tempfile
import unittest

from acl_factory.queue_db import LeaseLost, Queue


DAY = "2026-12-17"


class QueueTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "factory.db"
        self.now = 0
        self.q = Queue(self.path, lambda: self.now)

    def test_only_one_claim(self):
        def acquire(_):
            worker = Queue(self.path)
            worker.enqueue(DAY)
            return worker.claim()

        with ThreadPoolExecutor(max_workers=8) as pool:
            results = list(pool.map(acquire, range(16)))
        self.assertEqual(len([j for j in results if j]), 1)
        self.assertEqual(self.q.summary()["running"], 1)

    def test_expiry_and_restart(self):
        self.q.enqueue(DAY)
        token = self.q.claim()["token"]
        self.now = 800
        self.q.save(token, "teacher", {"a": "你好"})
        self.q.save(token, "teacher", {"a": "你好"})
        with self.assertRaises(ValueError):
            self.q.save(token, "teacher", {"a": "change"})
        restarted = Queue(self.path, lambda: self.now)
        self.now = 900
        self.assertIsNone(restarted.claim())
        self.now = 1700
        self.assertRaises(LeaseLost, self.q.finish, token)
        second = restarted.claim()
        self.assertNotEqual(token, second["token"])
        self.assertEqual(second["attempt"], 2)
        self.assertRaises(LeaseLost, self.q.save, token, "writer", {})
        self.assertRaises(LeaseLost, self.q.fail, token, "old")
        self.assertEqual(restarted.state(second["token"]), {"teacher":{"a":"你好"}})
        restarted.finish(second["token"])
        self.assertFalse(self.q.enqueue(DAY))
        self.assertFalse(self.q.retry(DAY))
        self.assertEqual(self.q.history(), [DAY])

    def test_backoff_quarantine_and_retry(self):
        self.q.enqueue(DAY)
        for i in range(3):
            job = self.q.claim()
            self.assertEqual(job["attempt"], i + 1)
            self.q.fail(job["token"], "provider_429")
            self.now += (60 << i) - 1
            self.assertIsNone(self.q.claim())
            self.now += 1
        self.assertIsNone(self.q.claim())
        self.assertEqual(self.q.summary()["quarantined"], 1)
        self.assertTrue(self.q.retry(DAY))
        self.assertEqual(self.q.claim()["attempt"], 1)
        with closing(sqlite3.connect(self.path)) as db:
            events = list(db.execute("SELECT event,detail FROM queue_events ORDER BY id"))
        self.assertIn(("quarantined","provider_429"), events)
        self.assertIn(("manual_retry",""), events)

    def test_expiry_is_bounded(self):
        self.q.enqueue(DAY)
        for attempt in (1, 2, 3):
            self.assertEqual(self.q.claim()["attempt"], attempt)
            self.now += 900
        self.assertIsNone(self.q.claim())
        self.assertEqual(self.q.summary()["quarantined"], 1)

    def test_history(self):
        for invalid in ("20261217", "2026-02-29", "fake"):
            self.assertRaises(ValueError, self.q.enqueue, invalid)
        for day in range(17, 0, -1):
            self.q.enqueue(f"2026-12-{day:02d}")
        for day in range(1, 18):
            job = self.q.claim()
            self.assertEqual(job["day"], f"2026-12-{day:02d}")
            self.q.finish(job["token"])
        self.assertEqual(len(self.q.history()), 14)
        self.assertEqual(self.q.history()[0], DAY)
