"""Authenticated reservations for Render. A missing receipt never authorizes inference."""

import http.client
import json
import os
import re
import time
from uuid import UUID

from .quota import Denied, Ledger, _delay, _number


class RemoteLedger:
    def __init__(self):
        self.pending = {}

    def request(self, **payload):
        host = os.getenv("STORAGE_HOST", "")
        token = os.getenv("STORAGE_WORKER_TOKEN", "")
        if not re.fullmatch(r"[a-z0-9]+\.supabase\.co", host) or not re.fullmatch(
            "[0-9a-f]{64}", token
        ):
            raise Denied("ledger_config")
        conn = http.client.HTTPSConnection(host, timeout=10)
        try:
            conn.request(
                "POST",
                "/functions/v1/lesson-quota",
                json.dumps(payload).encode(),
                {
                    "Authorization": "Bearer " + token,
                    "Content-Type": "application/json",
                },
            )
            res = conn.getresponse()
            if res.status != 200:
                raise Denied("ledger_unavailable")
            return json.loads(res.read(256))
        except (OSError, ValueError, http.client.HTTPException):
            raise Denied("ledger_unavailable") from None
        finally:
            conn.close()

    def reserve(self, name, units):
        result = self.request(name=name, units=units)
        if result in ("quota", "disabled"):
            raise Denied(result)
        try:
            self.pending[name] = str(UUID(str(result)))
        except ValueError:
            raise Denied("ledger_receipt") from None

    def observe(self, name, status, headers):
        h = {k.lower(): v for k, v in headers.items()}
        wait = int(_delay(h.get("retry-after"), time.time()) + 0.999)
        requests = _number(
            h.get("x-ratelimit-remaining-requests", h.get("ratelimit-remaining"))
        )
        tokens = _number(h.get("x-ratelimit-remaining-tokens"))
        if requests == 0 or (tokens is not None and tokens < 4000):
            wait = max(wait, 60)
        if (
            self.request(
                name=name,
                ticket=self.pending.pop(name),
                status=status,
                wait=min(wait, 604800),
            )
            != "ok"
        ):
            raise Denied("ledger_observe")


def lesson_ledger():
    if any(
        os.getenv(k)
        for k in ("RENDER", "STORAGE_HOST", "STORAGE_WORKER_TOKEN", "CRON_SECRET")
    ):
        return RemoteLedger()
    return Ledger("/tmp/mandarin-v2-quota.sqlite")


def throttle(state, key, status, headers):
    import random

    if status == 200:
        state.pop(key, None)
    if status != 429:
        return 0
    count = state[key] = min(state.get(key, 0) + 1, 5)
    delay = (300, 900, 2700, 7200, 21600)[count - 1]
    retry = _delay(
        {k.lower(): v for k, v in headers.items()}.get("retry-after"), time.time()
    )
    return max(int(retry + 0.999), min(21600, delay + random.randint(0, 30)))
