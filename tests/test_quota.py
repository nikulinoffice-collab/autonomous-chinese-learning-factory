import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from acl_factory.gateway import Budget, Denied
from acl_factory.quota import Ledger


@patch.dict(os.environ, {"ZAI_API_KEY": "test", "GROQ_API_KEY": "test"})
class QuotaTests(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.path = Path(work.name) / "cloud.db"
        self.now = 1800000000

    def ledger(self, **kwargs):
        return Ledger(self.path, clock=lambda: self.now, **kwargs)

    def test_rolling_limits_survive_restart(self):
        for _ in range(7):
            self.ledger().reserve("ocr", 1)
        with self.assertRaises(Denied):
            self.ledger().reserve("ocr", 1)
        self.now += 86400
        self.ledger().reserve("ocr", 1)
        self.assertEqual(self.ledger().summary()["ocr"]["calls"], 1)

    def test_unknown_and_oversized(self):
        for name, units in [("mistral", 1), ("exa", 0), ("zai", 4001), ("ocr", True)]:
            with self.assertRaises(Denied):
                self.ledger().reserve(name, units)

    def test_minute_guard(self):
        db = self.ledger()
        db.reserve("groq", 4000)
        db.reserve("groq", 4000)
        with self.assertRaises(Denied):
            self.ledger().reserve("groq", 1)
        self.now += 60
        self.ledger().reserve("groq", 4000)

    def test_retry_after_and_preflight(self):
        events = []
        def sync():
            # A different connection can read the committed state before network I/O.
            events.append(self.ledger().summary()["groq"]["calls"])

        def transport(host, *_):
            if host == "api.z.ai":
                self.assertEqual(events, [0])
                return 429, {}, {"Retry-After": "600"}
            self.assertEqual(events[-1], 1)
            return 200, {"choices":[{"message":{"content":"ok"}}]}, {}

        b = Budget(transport, ledger=self.ledger(checkpoint=sync))
        self.assertEqual(b.complete("glm-4.7-flash", "test", 20), "ok")
        self.now += 599
        with self.assertRaises(Denied):
            self.ledger().reserve("zai", 20)
        self.now += 1
        self.ledger().reserve("zai", 20)
        self.assertEqual(self.ledger().summary()["zai"]["calls"], 2)

    def test_fail_closed_on_save_error(self):
        def fail():
            raise OSError("off-line")
        b = Budget(lambda *_: self.fail(), ledger=self.ledger(checkpoint=fail))
        with self.assertRaisesRegex(Denied, "quota_checkpoint"):
            b.complete("glm-4.7-flash", "test", 20)

    def test_remote_hints_and_billing(self):
        db = self.ledger()
        db.observe("groq", 200, {"X-RateLimit-Remaining-Tokens":"15"})
        db.observe("zai", 200, {"X-RateLimit-Remaining-Requests":"0"})
        db.observe("cloudflare", 402, {})
        for provider in ("groq", "zai", "cloudflare"):
            with self.assertRaises(Denied):
                self.ledger().reserve(provider, 16)
        self.now += 61
        self.ledger().reserve("groq", 16)
        with self.assertRaises(Denied):
            self.ledger().reserve("cloudflare", 16)
