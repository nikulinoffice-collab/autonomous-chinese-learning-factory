"""Cloudflare Workers Free, fixed Aura-2 voices and one reservation per batch."""

import base64
import http.client
import json
import os
import re
import subprocess
import time

from .audio_qc import inspect_clip
from .lesson_budget import RemoteLedger
from .quota import Denied
from .studio import RATE

HOST = "api.cloudflare.com"
SPEAKERS = ("orpheus", "luna")
LIMIT = 3400


def credentials():
    account = os.getenv("CLOUDFLARE_ACCOUNT_ID", "").strip()
    token = os.getenv("CLOUDFLARE_API_TOKEN", "").strip()
    if not re.fullmatch("[a-fA-F0-9]{32}", account) or not token:
        raise Denied("credentials")
    return account, token


def decode(data):
    import numpy as np

    if data.startswith(b"{"):
        result = json.loads(data)["result"]
        data = base64.b64decode(
            result["audio"] if isinstance(result, dict) else result, validate=True
        )
    if not data.startswith((b"RIFF", b"ID3", b"\xff", b"OggS", b"fLaC")):
        raise ValueError("audio format")
    pcm = subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-protocol_whitelist",
            "pipe",
            "-i",
            "pipe:0",
            "-t",
            "18",
            "-ac",
            "1",
            "-ar",
            str(RATE),
            "-f",
            "s16le",
            "pipe:1",
        ],
        input=data,
        capture_output=True,
        check=True,
        timeout=12,
    ).stdout
    x = np.frombuffer(pcm, dtype="<i2").astype(float) / 32768
    active = np.flatnonzero(abs(x) > 0.008)
    if (
        len(active) < 100
        or len(x) >= RATE * 18
        or np.count_nonzero(abs(x) > 0.999) > len(x) * 0.002
    ):
        raise ValueError("signal")
    x = x[max(0, active[0] - 960) : active[-1] + 1800]
    x *= min(0.103 / np.sqrt(np.mean(x * x)), 0.86 / np.max(abs(x)))
    x[:120] *= np.linspace(0, 1, 120)
    x[-120:] *= np.linspace(1, 0, 120)
    output = (x * 32767).astype("<i2").tobytes()
    inspect_clip(output)
    return output


def synthesize(lines):
    from .recovery import current, digest

    job = current.get()

    def cache(v, t):
        return "pcm-" + digest(("aura2/" + v + "/" + t).encode())

    account, token = credentials()
    unique = list(dict.fromkeys(lines))
    if not unique or any(
        v not in SPEAKERS or not t.strip() or len(t) > 300 for v, t in unique
    ):
        raise Denied("input")
    clips = {}
    if job:
        for v, t in unique:
            saved = job.load(cache(v, t))
            if saved is not None:
                inspect_clip(saved)
                clips[v, t] = saved
        unique = [key for key in unique if key not in clips]
        if not unique:
            return clips
    units = sum(len(t) for _, t in unique)
    if units > LIMIT:
        raise Denied("budget")
    ledger = RemoteLedger()
    ledger.reserve("aura", units)
    deadline = time.monotonic() + 600

    conn = http.client.HTTPSConnection(HOST, timeout=20)
    status = 503
    headers = {}
    try:
        for voice, text in unique:
            status = 503
            if time.monotonic() > deadline:
                raise Denied("deadline")
            body = json.dumps(
                {"text": text, "speaker": voice, "encoding": "mp3"}
            ).encode()
            conn.request(
                "POST",
                f"/client/v4/accounts/{account}/ai/run/@cf/deepgram/aura-2-en",
                body,
                {
                    "Authorization": "Bearer " + token,
                    "Content-Type": "application/json",
                },
            )
            res = conn.getresponse()
            status = res.status
            headers = res.headers
            if status != 200:
                raise Denied("cloudflare_" + str(status))
            data = res.read(1500001)
            status = 502
            if len(data) > 1500000:
                raise Denied("oversize")
            clips[voice, text] = decode(data)
            if job:
                job.save(cache(voice, text), clips[voice, text])
        status = 200
        print("Aura verified", len(clips), "clips", units, "characters", flush=True)
        return clips
    finally:
        conn.close()
        ledger.observe("aura", status, headers)


FAILURES = (
    Denied,
    OSError,
    ValueError,
    TypeError,
    KeyError,
    http.client.HTTPException,
    subprocess.SubprocessError,
)


def sample():
    lines = [
        ("orpheus", "Welcome to Mandarin Minutes! Let's practice a greeting together."),
        ("luna", "Imagine we just met at a tea shop. How would you say hello?"),
    ]
    clips = synthesize(lines)
    pcm = bytes(4800) + bytes(RATE).join(clips[line] for line in lines) + bytes(4800)
    return subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-f",
            "s16le",
            "-ar",
            str(RATE),
            "-ac",
            "1",
            "-i",
            "pipe:0",
            "-b:a",
            "64k",
            "-f",
            "mp3",
            "pipe:1",
        ],
        input=pcm,
        capture_output=True,
        timeout=15,
        check=True,
    ).stdout
