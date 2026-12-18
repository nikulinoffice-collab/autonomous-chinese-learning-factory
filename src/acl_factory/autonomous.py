"""Private 30-day production worker. No paid model, uploader or operator session."""

import hashlib
import hmac
import json
import os
import re
import subprocess
import tempfile
import threading
import zipfile
from datetime import datetime
from http.client import HTTPSConnection
from http.server import BaseHTTPRequestHandler, HTTPServer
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


def build(root, n):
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
    subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-xerror",
            "-threads",
            "1",
            "-i",
            str(video),
            "-f",
            "null",
            "-",
        ],
        check=True,
        timeout=240,
    )
    captions = (package / "lesson.srt").read_text()
    if captions.count("Your turn") < (20 if voice == "directed" else 28) or not all(
        p.hanzi in captions for p in course()[n - 1].phrases
    ):
        raise ValueError("missing exercise")
    (package / "run.json").write_text(
        json.dumps(
            {
                "opening": source,
                "number": n,
                "verified_at": datetime.now(NY).isoformat(),
                "publication": False,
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


class Store:
    def request(self, method, path, body=None):
        host = os.environ["STORAGE_HOST"]
        if not re.fullmatch(r"[a-z0-9]+\.supabase\.co", host):
            raise ValueError("storage host")
        token = os.environ["STORAGE_WORKER_TOKEN"]
        if not re.fullmatch(r"[a-f0-9]{64}", token):
            raise ValueError("storage worker token")
        conn = HTTPSConnection(host, timeout=100)
        headers = {
            "Authorization": "Bearer " + token,
            "x-upsert": "false",
            "Content-Type": "application/json"
            if path.startswith("list/")
            else "application/zip",
        }
        try:
            conn.request(method, "/functions/v1/lesson-store/" + path, body, headers)
            response = conn.getresponse()
            data = response.read(16_000_001)
            if response.status not in (200, 201):
                raise RuntimeError(f"storage {response.status}")
            return data
        finally:
            conn.close()

    def history(self):
        items = json.loads(
            self.request("POST", "list/" + BUCKET, b'{"prefix":"","limit":100}')
        )
        return sorted(
            (x["name"], datetime.fromisoformat(x["created_at"]).astimezone(NY).date())
            for x in items
        )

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
    if len(done) >= len(course()) or (done and done[-1][1] >= today):
        return "idle"
    n = len(done) + 1
    with tempfile.TemporaryDirectory() as work:
        data = make(Path(work), n)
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
            print("diagnostic verified", len(package), flush=True)
    except (
        OSError,
        RuntimeError,
        ValueError,
        KeyError,
        subprocess.SubprocessError,
    ) as exc:
        print("diagnostic failed", type(exc).__name__, flush=True)
    finally:
        lock.release()


def run():
    try:
        print(cycle(Store(), datetime.now(NY).date()), flush=True)
    except (
        OSError,
        RuntimeError,
        ValueError,
        KeyError,
        subprocess.SubprocessError,
    ) as exc:
        print("failed", type(exc).__name__, flush=True)
    finally:
        lock.release()


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        self.send_response(200 if self.path == "/health" else 404)
        self.end_headers()

    def do_POST(self):
        secret = os.environ["CRON_SECRET"]
        if self.path not in ("/daily", "/check-lesson") or not hmac.compare_digest(
            self.headers.get("Authorization", "").encode(),
            ("Bearer " + secret).encode(),
        ):
            self.send_error(403)
            return
        if os.getenv("PAUSED") == "true":
            self.send_error(503)
            return
        if not all(os.getenv(k) for k in ("STORAGE_HOST", "STORAGE_WORKER_TOKEN")):
            self.send_error(503)
            return
        if not lock.acquire(False):
            self.send_error(409)
            return
        threading.Thread(target=run if self.path == "/daily" else check_lesson).start()
        self.send_response(202)
        self.end_headers()


if __name__ == "__main__":
    if len(os.environ["CRON_SECRET"]) < 32:
        raise SystemExit("invalid cron secret")
    HTTPServer(("0.0.0.0", int(os.getenv("PORT", "8080"))), Handler).serve_forever()
