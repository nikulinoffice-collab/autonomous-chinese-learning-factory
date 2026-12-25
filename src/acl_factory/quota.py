"""Local policy limits, not provider billing guarantees. Use unbilled accounts only."""
import sqlite3
import time
from contextlib import closing, contextmanager
from email.utils import parsedate_to_datetime


class Denied(Exception):
    """A safe, non-secret reason for stopping a request."""


# Four manual runs plus a scheduled job and two retries. Units are reserved
# UTF-8 bytes + answer tokens + margin for text, and work units for tools.
# Never use the text estimate as a measure of Cloudflare neurons or dollars.
CAPS = {name: (7, 28_000) for name in ("zai", "cloudflare", "openrouter")}
CAPS["openrouter"] = (45, 180_000)
CAPS["groq"] = (14, 56_000)
# Characters of the Chinese voice with their tags. The month is counted by the database: 3 of the 4 free million.
CAPS["google"] = (40, 160_000)
CAPS.update({name: (7, 7) for name in ("exa", "firecrawl", "ocr", "horde", "mistral-list")})


def _number(value):
    text = str(value).strip()
    return int(text) if text.isascii() and text.isdigit() and len(text) <= 12 else None


def _delay(value, now):
    seconds = _number(value)
    if seconds is not None:
        return seconds
    try:
        return max(0, parsedate_to_datetime(str(value)).timestamp() - now)
    except (TypeError, ValueError, OverflowError, OSError):
        return 0


class Ledger:
    """Reserve atomically and sync before I/O. Failed calls stay charged."""

    def __init__(self, path, checkpoint=lambda: None, *, clock=time.time):
        self.path, self.checkpoint, self.clock = path, checkpoint, clock
        with self._db() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS quota_calls(
                name TEXT NOT NULL, ts REAL NOT NULL, units INTEGER NOT NULL)""")
            db.execute("""CREATE TABLE IF NOT EXISTS quota_hints(
                name TEXT PRIMARY KEY, until REAL NOT NULL, observed REAL NOT NULL,
                requests INTEGER, tokens INTEGER)""")

    @contextmanager
    def _db(self):
        with closing(sqlite3.connect(self.path, timeout=10)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            yield db

    def _sync(self):
        try:
            self.checkpoint()
        except Exception as exc:
            raise Denied("quota_checkpoint") from exc

    def reserve(self, name, units):
        if name not in CAPS or type(units) is not int or units <= 0:
            raise Denied("quota_input")
        daily_calls, daily_units = CAPS[name]
        if units > daily_units // daily_calls:
            raise Denied("quota_input")
        with self._db() as db:
            now = self.clock()
            db.execute("DELETE FROM quota_calls WHERE ts<=?", (now - 86400,))
            day = now - now % 86400 if name == "openrouter" else now - 86400
            n, used, minute = db.execute(
                """SELECT count(*) filter(where ts>=?), coalesce(sum(units) filter(where ts>=?),0),
                   coalesce(sum(CASE WHEN ts>? THEN units ELSE 0 END),0)
                   FROM quota_calls WHERE name=?""", (day, day, now - 60, name)).fetchone()
            if n >= daily_calls or used + units > daily_units or minute + units > 8000:
                raise Denied("quota")
            hint = db.execute("SELECT until,observed,requests,tokens FROM quota_hints WHERE name=?",
                              (name,)).fetchone()
            if hint:
                until, observed, requests, tokens = hint
                if now < until or (now < observed + 60 and (
                        (requests is not None and requests < 1) or
                        (tokens is not None and tokens < units))):
                    raise Denied("quota")
                db.execute("UPDATE quota_hints SET requests=requests-1,tokens=tokens-? WHERE name=?",
                           (units, name))
            db.execute("INSERT INTO quota_calls VALUES (?,?,?)", (name, now, units))
        self._sync()

    def observe(self, name, status, headers):
        if name not in CAPS:
            raise Denied("quota_input")
        h = {k.lower(): v for k, v in headers.items()}
        requests = _number(h.get("x-ratelimit-remaining-requests", h.get("ratelimit-remaining")))
        tokens = _number(h.get("x-ratelimit-remaining-tokens"))
        now = self.clock()
        delay = _delay(h.get("retry-after"), now)
        if status == 429:
            delay = max(delay, 60)
        if status in (401, 402, 403):
            delay = max(delay, 86400)
        if not delay and requests is None and tokens is None:
            return
        with self._db() as db:
            db.execute("""INSERT INTO quota_hints VALUES (?,?,?,?,?)
                ON CONFLICT(name) DO UPDATE SET until=max(until,excluded.until),
                observed=excluded.observed,requests=excluded.requests,tokens=excluded.tokens""",
                       (name, now + delay, now, requests, tokens))
        self._sync()

    def summary(self):
        now = self.clock()
        with self._db() as db:
            used = {name: (n, units) for name, n, units in db.execute(
                "SELECT name,count(*),sum(units) FROM quota_calls WHERE ts>? AND (name!='openrouter' OR ts>=?) GROUP BY name",
                (now - 86400, now - now % 86400))}
            cooldown = dict(db.execute("SELECT name,until FROM quota_hints WHERE until>?", (now,)))
        return {name: {"calls": used.get(name, (0, 0))[0], "limit": count,
                       "units": used.get(name, (0, 0))[1], "unit_limit": cap,
                       "blocked_until": cooldown.get(name)}
                for name, (count, cap) in CAPS.items()}
