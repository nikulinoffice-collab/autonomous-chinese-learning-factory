"""The Chinese voice of written lessons: Google Cloud Text-to-Speech, the reading and the tone of every syllable are given.

Owner's decision, December 25: the free local voice added a syllable to slow phrases and lost the tones of single words.
Lessons of the models and released ones keep yunxi.py, otherwise they cannot be restored.
"""

import base64
import json
import os
import subprocess
import sys
import urllib.error
import urllib.request

from .audio_qc import inspect_clip
from .lesson_budget import lesson_ledger
from .quota import Denied
from .studio import RATE
from .yunxi import path_for, script

URL = "https://texttospeech.googleapis.com/v1/text:synthesize"
# {the woman speaks: her voice, then others if the check does not recognise the phrase}. The last one is of the other
# speaker: one line in a different voice is better than a course that stops.
VOICES = {
    False: ("cmn-CN-Wavenet-C", "cmn-CN-Wavenet-B", "cmn-CN-Wavenet-A"),
    True: ("cmn-CN-Wavenet-A", "cmn-CN-Wavenet-D", "cmn-CN-Wavenet-C"),
}
# One reservation of the ledger. Google counts the characters of the tags too.
BATCH = 3900


class Mispronounced(ValueError):
    """The phrase sounds wrong in every voice. Such a lesson is not made."""


def ssml(py, z, text):
    """The spoken tones, clause by clause like yunxi.tokens. 0 is a light syllable, ü is written v."""
    from pypinyin.contrib.tone_convert import to_normal

    from .punctuation import clauses
    from .tones import CURLED, pronounced

    syllables, parts, out, at = py.split(), clauses(text), "", 0
    if len(syllables) != len(z):
        raise ValueError("reading of a phrase")
    if "".join(part for part, _ in parts) != z:
        parts = [(z, "。")]
    for part, mark in parts:
        said = syllables[at : at + len(part)]
        at += len(part)
        sounds = [[to_normal(s).replace("ü", "v"), str(t % 5)] for s, t in zip(said, pronounced(" ".join(said), part), strict=True)]
        for k in range(len(said) - 1, 0, -1):
            if said[k] == CURLED:
                # hái and r are one syllable for the voice: hair2.
                sounds[k - 1][0] += sounds.pop(k)[0]
        reading = " ".join("".join(x) for x in sounds)
        out += f'<phoneme alphabet="pinyin" ph="{reading}">{part}</phoneme>{mark}'
    return f"<speak>{out}</speak>"


def credentials():
    """The key stays in the environment and never gets into a message."""
    key = os.getenv("GOOGLE_TTS_KEY", "").strip()
    if not key:
        raise Denied("credentials")
    return key


def ask(body, voice, key):
    """One request."""
    request = urllib.request.Request(
        URL,
        json.dumps({
            "input": {"ssml": body},
            "voice": {"languageCode": "cmn-CN", "name": voice},
            "audioConfig": {"audioEncoding": "LINEAR16", "sampleRateHertz": RATE},
        }).encode(),
        {"Content-Type": "application/json", "X-Goog-Api-Key": key},
    )
    with urllib.request.urlopen(request, timeout=30) as answer:
        data = base64.b64decode(json.loads(answer.read(4_000_000))["audioContent"], validate=True)
    if not data.startswith(b"RIFF"):
        raise ValueError("audio format")
    return data[data.index(b"data") + 8 :]


def polish(pcm):
    import numpy as np

    x = np.frombuffer(pcm[: len(pcm) // 2 * 2], dtype="<i2").astype(float) / 32768
    active = np.flatnonzero(abs(x) > 0.006)
    if len(active) < 300:
        raise ValueError("silent Mandarin")
    x = x[max(0, active[0] - 2160) : active[-1] + 3840]
    x[:240] *= np.linspace(0, 1, 240)
    x[-480:] *= np.linspace(1, 0, 480)
    x *= min(0.105 / np.sqrt(np.mean(x * x)), 0.83 / max(abs(x)))
    out = (x * 32767).astype("<i2").tobytes()
    inspect_clip(out)
    return out


def batches(rows):
    size, batch = 0, []
    for row in rows:
        if batch and size + len(row[1]) > BATCH:
            yield batch
            size, batch = 0, []
        size += len(row[1])
        batch.append(row)
    if batch:
        yield batch


def record(rows):
    """{characters: sound} for rows (characters, ssml, voice). The free allowance is reserved before any request."""
    out, key = {}, credentials()
    for batch in batches(rows):
        ledger = lesson_ledger()
        ledger.reserve("google", sum(len(body) for _, body, _ in batch))
        status, headers = 503, {}
        try:
            for z, body, voice in batch:
                out[z] = polish(ask(body, voice, key))
            status = 200
        except urllib.error.HTTPError as exc:
            status, headers = exc.code, exc.headers
            raise Denied(f"google_{status}") from None
        finally:
            ledger.observe("google", status, headers)
    return out


def check(root, clips, lines):
    """The phrases that do not sound like their text. The recogniser lives in its own process and frees its memory."""
    for z, data in clips.items():
        path_for(root, z).with_suffix(".try").write_bytes(data)
    (root / "hearing.json").write_text(json.dumps({z: lines[z][0] for z in clips}))
    subprocess.run([sys.executable, "-m", "acl_factory.hearing", str(root)], check=True, timeout=300)
    return json.loads((root / "heard.json").read_text())


def prepare_audio(root, blocks, checkpoint=None):
    lines = {z: row for z, row in script(blocks).items() if not path_for(root, z).exists()}
    todo, wrong = dict(lines), {}
    for turn in range(3):
        # A few phrases at a time: a restarted worker keeps what is already checked.
        names = list(todo)
        for part in (names[i : i + 12] for i in range(0, len(names), 12)):
            clips = record([(z, ssml(todo[z][0], z.split("/")[0], todo[z][1]), VOICES[bool(todo[z][2])][turn]) for z in part])
            bad = check(root, clips, todo)
            for z in part:
                if z in bad:
                    wrong[z] = bad[z]
                    continue
                wrong.pop(z, None)
                path_for(root, z).write_bytes(clips[z])
                if checkpoint:
                    checkpoint(z)
        todo = {z: lines[z] for z in wrong}
    if wrong:
        raise Mispronounced("; ".join(f"{z}: {why}" for z, why in wrong.items()))

    def speak(lang, text, slow, tempo=1):
        """The recording is made at the natural speed and slowed down once: slow speech from the voice itself is worse."""
        data = path_for(root, text).read_bytes()
        return data if tempo == 1 else stretch(data, tempo)

    return speak


def stretch(data, tempo):
    return subprocess.run(
        ["ffmpeg", "-v", "error", "-f", "s16le", "-ar", str(RATE), "-ac", "1", "-i", "-", "-af", f"atempo={tempo:.3f}", "-f", "s16le", "-"],
        input=data, capture_output=True, check=True, timeout=15,
    ).stdout
