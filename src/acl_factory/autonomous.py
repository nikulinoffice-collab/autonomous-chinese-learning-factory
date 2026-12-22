"""Continuous private production worker. Distribution has a separate authenticated route."""

import hashlib
import hmac
import json
import os
import re
import subprocess
import tempfile
import threading
import time
import zipfile
from datetime import datetime
from http.client import HTTPException, HTTPSConnection
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from zoneinfo import ZoneInfo

from .gateway import Budget, Denied
from .studio import course, render, script

NY = ZoneInfo("America/New_York")
BUCKET = "mandarin-private"
lock = threading.Lock()


def plan(n, gateway):
    rows = script(n)
    topic = course()[n - 1].topic
    prompt = (
        f"Create one playful English opening for a beginner Mandarin class on {topic}. "
        "Use 6 to 12 simple English words. No quotes, numbers, links or translations. "
        "Reply only with the sentence."
    )
    try:
        answer = gateway.generate("openrouter/free", prompt, 128).strip()
    except Denied:
        return rows, "local"
    if (
        not re.fullmatch(r"[A-Za-z][A-Za-z ,!?'.-]{10,72}", answer)
        or not 6 <= len(answer.split()) <= 12
    ):
        return rows, "local"
    rows[0] = (0, answer, rows[0][2])
    return rows, "openrouter/free"


def verify_decode(video):
    result = subprocess.run(
        [
            "ffmpeg",
            "-v",
            "info",
            "-nostats",
            "-xerror",
            "-threads",
            "1",
            "-i",
            str(video),
            "-vf",
            "blackdetect=d=2:pix_th=0.1:pic_th=0.98",
            "-f",
            "null",
            "-",
        ],
        check=True,
        stderr=subprocess.PIPE,
        timeout=240,
    )

    if any(
        float(t) >= 2 for t in re.findall(rb"black_duration:([0-9.]+)", result.stderr)
    ):
        raise ValueError("sustained black frames")


def build(root, n):
    started = time.monotonic()
    voice = os.getenv("STUDIO_VOICE", "draft")
    if voice == "directed":
        from .production_team import produce

        package = root / "lesson"
        source = produce(package, n, datetime.now(NY).date().isoformat())
    else:
        if voice == "recorded":
            rows, source = script(n), "kokoro-v1"
        elif voice in ("draft", "kokoro"):
            rows, source = plan(n, Budget())
        else:
            raise ValueError("voice")
        package = root / "lesson"
        try:
            render(package, n, voice, rows=rows)
        except ValueError as exc:
            if source in ("local", "kokoro-v1") or "speech overflow" not in str(exc):
                raise
            source = "local"
            package = root / "retry"
            render(package, n, voice)
    video = package / "lesson.mp4"
    verify_decode(video)
    captions = (package / "lesson.srt").read_text()
    if voice == "directed":
        report = json.loads((package / "teaching.json").read_text())
        targets = [z for z, _, _ in report.get("targets", report["introduced"])]
    else:
        targets = [p.hanzi for p in course()[n - 1].phrases]
    if (
        captions.count("Your turn") < (20 if voice == "directed" else 28)
        or not targets
        or not all(z in captions for z in targets)
    ):
        raise ValueError("missing exercise")
    (package / "run.json").write_text(
        json.dumps(
            {
                "opening": source,
                "number": n,
                "verified_at": datetime.now(NY).isoformat(),
                "publication": False,
                "format": 12,
                "release": 13,
                "elapsed": round(time.monotonic() - started),
            }
        )
    )
    archive = root / "lesson.zip"
    with zipfile.ZipFile(archive, "w") as z:
        for path in sorted(package.iterdir()):
            z.write(path, path.name)
    if archive.stat().st_size > 16_000_000:
        raise ValueError("storage cap")
    return archive.read_bytes()


class TransientStorage(RuntimeError):
    pass


class Store:
    def request(self, method, path, body=None, *, preview=False):
        # Storage list is a read despite its POST verb. Never replay a mutation.
        safe = not preview and (
            (method == "GET" and path.startswith("authenticated/" + BUCKET + "/"))
            or (method == "POST" and path == "list/" + BUCKET)
            or (
                method == "POST"
                and path == "job"
                and json.loads(body).get("op") == "get"
            )
        )
        for attempt in range(3):
            try:
                return self._once(method, path, body, preview=preview)
            except (OSError, HTTPException, TransientStorage):
                if not safe or attempt == 2:
                    raise
                time.sleep(2**attempt)

    def _once(self, method, path, body, *, preview):
        host = os.environ["STORAGE_HOST"]
        if not re.fullmatch(r"[a-z0-9]+\.supabase\.co", host):
            raise ValueError("storage host")
        token = os.environ["STORAGE_WORKER_TOKEN"]
        if not re.fullmatch(r"[a-f0-9]{64}", token):
            raise ValueError("storage worker token")
        conn = HTTPSConnection(host, timeout=12 if path == "job" else 100)
        headers = {
            "Authorization": "Bearer " + token,
            "x-upsert": "false",
            "Content-Type": "video/mp4"
            if preview
            else "application/json"
            if path.startswith("list/")
            else "application/zip",
        }
        try:
            if path.startswith(BUCKET + "/") and method == "POST":
                headers["x-lease"] = self.lease
            endpoint = "lesson-preview" if preview else "lesson-store"
            conn.request(
                method, "/functions/v1/" + endpoint + "/" + path, body, headers
            )
            response = conn.getresponse()
            data = response.read(16_000_001)
            if response.status in (502, 503, 504, 520, 522, 524):
                raise TransientStorage(f"storage {response.status}")
            if response.status not in (200, 201):
                raise RuntimeError(f"storage {response.status}")
            return data
        finally:
            conn.close()

    def preview(self, root, n, kind):
        if kind not in ("daily", "test") or n < 1:
            raise ValueError("preview destination")
        video = (root / "lesson" / "lesson.mp4").read_bytes()
        digest = hashlib.sha256(video).hexdigest()
        path = f"{kind}/{n:02}-{digest}.mp4"
        for attempt in range(3):
            try:
                reply = json.loads(self.request("POST", path, video, preview=True))
                if not isinstance(reply, dict) or reply.get("sha256") != digest:
                    raise ValueError("preview receipt")
                print("private preview verified", kind, n, len(video), flush=True)
                return
            except (OSError, RuntimeError, ValueError, HTTPException):
                if attempt == 2:
                    raise
                time.sleep(2**attempt)

    def history(self):
        items = {}
        while True:
            body = json.dumps({"offset": len(items)}).encode()
            page = json.loads(self.request("POST", "list/" + BUCKET, body))
            if not isinstance(page, list) or len(page) > 100:
                raise ValueError("archive page")
            for x in page:
                name = x["name"]
                if name in items or not re.fullmatch(
                    r"(?:0[1-9]|[1-9][0-9]+)\.zip", name
                ):
                    raise ValueError("archive name")
                items[name] = (
                    datetime.fromisoformat(x["created_at"]).astimezone(NY).date()
                )
            if len(page) < 100:
                return sorted(items.items(), key=lambda pair: int(pair[0][:-4]))

    def put(self, name, data):
        self.request("POST", BUCKET + "/" + name, data)
        check = self.request("GET", "authenticated/" + BUCKET + "/" + name)
        if hashlib.sha256(check).digest() != hashlib.sha256(data).digest():
            raise ValueError("readback")


def cycle(store, today, make=build):
    done = store.history()
    for i, (name, day) in enumerate(done, 1):
        if name != f"{i:02}.zip" or (i > 1 and day <= done[i - 2][1]):
            raise ValueError("inconsistent archive")
    if done and done[-1][1] >= today:
        return "idle"
    n = len(done) + 1
    with tempfile.TemporaryDirectory() as work:
        data = make(Path(work), n)
        if (Path(work) / "lesson" / "lesson.mp4").exists():
            store.preview(Path(work), n, "daily")
        store.put(f"{n:02}.zip", data)
    return f"verified {n}"


def check_lesson():
    """Smoke test the deployed worker without consuming a course slot."""
    try:
        if os.getenv("STUDIO_VOICE") != "directed":
            print("diagnostic: directed voice disabled", flush=True)
            return
        with tempfile.TemporaryDirectory() as work:
            package = build(Path(work), 2)
            Store().preview(Path(work), 2, "test")
            print("diagnostic verified", len(package), flush=True)
    except (
        OSError,
        HTTPException,
        RuntimeError,
        ValueError,
        KeyError,
        subprocess.SubprocessError,
    ) as exc:
        print("diagnostic failed", type(exc).__name__, flush=True)
    finally:
        lock.release()


def distribute():
    try:
        from .distribution import tick

        tick(Store())
    except Exception as exc:
        from .recovery import where

        print("Distribution deferred", type(exc).__name__, where(exc), flush=True)
    finally:
        lock.release()


def run():
    from .recovery import process, where

    try:
        if os.getenv("STUDIO_VOICE") != "directed":
            raise ValueError("production profile")
        print(process(Store(), build), flush=True)
    except Denied as exc:
        # A spent quota or closed route is an expected wait. The next tick resumes it.
        print("waiting", exc, flush=True)
    except (
        OSError,
        HTTPException,
        RuntimeError,
        ValueError,
        KeyError,
        subprocess.SubprocessError,
    ) as exc:
        print("failed", type(exc).__name__, where(exc), flush=True)
    finally:
        lock.release()


class Handler(BaseHTTPRequestHandler):
    timeout = 30  # seconds without data before a silent connection is dropped

    def log_message(self, *args):
        pass

    def do_HEAD(self):
        from .public_site import serve

        if not serve(self):
            self.send_error(404)

    def do_GET(self):
        from .public_site import serve

        if serve(self):
            return
        if self.path.startswith("/oauth/youtube/"):
            from .youtube_link import handle

            return handle(self, Store())
        if self.path == "/monitor":
            self.send_response(303)
            self.send_header("Location", "https://t.me/MandarinMinutesFactoryBot")
            self.end_headers()
            return
        if self.path == "/status":
            self.send_error(410)
            return
        self.send_response(200 if self.path == "/health" else 404)
        self.end_headers()

    def do_POST(self):
        from .public_site import CONNECT, ORIGIN

        if self.path in CONNECT:
            if (
                self.headers.get("Origin") != ORIGIN
                or self.headers.get("Content-Length") != "9"
                or self.headers.get("Transfer-Encoding")
                or self.rfile.read(9) != b"agree=yes"
            ):
                self.send_error(403)
                return
            from .youtube_link import handle

            return handle(self, Store())
        secret = os.environ["CRON_SECRET"]
        if self.path not in (
            "/daily",
            "/distribution",
            "/check-lesson",
            "/check-voices",
        ) or not hmac.compare_digest(
            self.headers.get("Authorization", "").encode(),
            ("Bearer " + secret).encode(),
        ):
            self.send_error(403)
            return
        if os.getenv("PAUSED") == "true" or (
            self.path not in ("/daily", "/distribution")
            and os.getenv("ALLOW_DIAGNOSTICS") != "true"
        ):
            self.send_error(503)
            return
        if not all(os.getenv(k) for k in ("STORAGE_HOST", "STORAGE_WORKER_TOKEN")):
            self.send_error(503)
            return
        if not lock.acquire(False):
            self.send_error(409)
            return
        if self.path == "/check-voices":
            from . import aura

            try:
                audio = aura.sample()
            except aura.FAILURES as exc:
                print(
                    "Voice check failed",
                    str(exc) if isinstance(exc, Denied) else type(exc).__name__,
                    flush=True,
                )
                self.send_error(503)
                return
            finally:
                lock.release()
            import base64

            self.send_response(200)
            self.send_header("Content-Type", "text/plain")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(base64.b64encode(audio))
            return
        try:
            threading.Thread(
                target=distribute
                if self.path == "/distribution"
                else run
                if self.path == "/daily"
                else check_lesson
            ).start()
        except RuntimeError:
            lock.release()
            self.send_error(503)
            return
        self.send_response(202)
        self.end_headers()


if __name__ == "__main__":
    if len(os.environ["CRON_SECRET"]) < 32:
        raise SystemExit("invalid cron secret")
    if os.getenv("STUDIO_VOICE") == "directed":
        from .script_qa import preflight

        print("STEP 14 configuration verified, slots", preflight(), flush=True)
        from .recovery import bootstrap

        def reconcile():
            try:
                print("archive bootstrap", bootstrap(Store()), flush=True)
            except Exception as exc:
                print("bootstrap deferred", type(exc).__name__, flush=True)

        if os.getenv("PAUSED") != "true":
            threading.Thread(target=reconcile, daemon=True).start()
            from .free_routes import startup

            threading.Thread(target=startup, daemon=True).start()
    ThreadingHTTPServer(("0.0.0.0", int(os.getenv("PORT", "8080"))), Handler).serve_forever()
