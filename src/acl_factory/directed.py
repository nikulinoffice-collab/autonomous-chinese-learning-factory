import hashlib
import json
import subprocess
import sys
import tempfile
import wave
from pathlib import Path

from . import aura
from .audio_qc import contour_error, inspect_clip, mastering, verify
from .lesson_v2 import CHANNEL, ENDS, TITLES, Line, course, lesson_script, local_copy
from .studio import RATE, recorded_voice

UNIT = RATE // 10


def key(line):
    return (
        hashlib.sha256((line.speaker + line.style + line.text).encode()).hexdigest()
        + ".pcm"
    )


def prepare(root, n, blocks, *, cloud=True):
    speak = recorded_voice(n)
    inputs = {}
    for line in [v for block in blocks for v in block]:
        path = root / key(line)
        if path.exists():
            continue
        if line.phrase:
            normal = speak("z", line.text, False)
            data = normal
            if line.style == "slow":
                data = speak("z", line.text, True)
                if contour_error(normal, data) > 1:
                    # Use the verified normal take if stretching shifts voiced pitch.
                    data = normal
            path.write_bytes(data)
        else:
            inputs[path.name] = line
    if inputs and cloud:
        try:
            clips = aura.synthesize([(v.speaker, v.text) for v in inputs.values()])
            for filename, v in inputs.items():
                (root / filename).write_bytes(clips[v.speaker, v.text])
            return True
        except aura.FAILURES as exc:
            print(
                "Aura offline",
                str(exc) if isinstance(exc, aura.Denied) else type(exc).__name__,
                flush=True,
            )
    inputs = {k: (v.text, v.style) for k, v in inputs.items()}
    if inputs:
        (root / "input.json").write_text(json.dumps(inputs))
        subprocess.run(
            [sys.executable, "-m", "acl_factory.voice_v2", str(root)],
            check=True,
            timeout=650,
        )
    return False


def fit(blocks, n, root):
    events = []
    pos = 0
    for i, block in enumerate(blocks):
        end = ENDS[i] * 10
        slots = []
        for line in block:
            samples = (root / key(line)).stat().st_size // 2
            slots.append([line, (samples + UNIT - 1) // UNIT, round(line.gap * 10)])

        # Reserve a breath at paragraph boundaries before distributing spare time.
        if slots[-1][2] < 40:
            slots[-1][2] = max(slots[-1][2], 19)

        def remaining(end=end, pos=pos, slots=slots):
            return end - pos - sum(d + g for _, d, g in slots)

        while remaining() < 0 and any(x[0].optional for x in slots):
            slots.pop(max(j for j, x in enumerate(slots) if x[0].optional))
        if slots[-1][2] < 40:
            slots[-1][2] = max(slots[-1][2], 15)
        for x in reversed(slots):
            if remaining() >= 0:
                break
            x[2] = max(
                40 if x[2] >= 40 else 12 if x is slots[-1] else 6, x[2] + remaining()
            )
        if remaining() < 0:
            raise ValueError(f"section overflow {i} {remaining()}")
        # Use time left after actual synthesis for additional retrieval or shadowing.
        if i in (2, 3, 4, 5, 7, 8, 9, 10):
            count = 0
            while remaining() >= 45:
                p = course()[n - 1].phrases[(count + i) % 2]
                line = Line(p.hanzi, "slow" if count % 2 else "model", 4, p)
                dur = ((root / key(line)).stat().st_size // 2 + UNIT - 1) // UNIT
                if dur + 45 > remaining():
                    break
                slots.append([line, dur, 45])
                count += 1
        # Retain a spoken voice even for brief intros/outros on faster TTS engines.
        ordinary_cap = 30
        if i in (0, 1, 11) and remaining() > sum(30 - x[2] for x in slots):
            ordinary_cap = 38
        while remaining() > 0:
            for x in slots:
                if not remaining():
                    break
                if x[2] < (80 if x[2] >= 40 else ordinary_cap):
                    x[2] += 1
            if all(x[2] >= (80 if x[2] >= 40 else ordinary_cap) for x in slots):
                break
        if remaining():
            raise ValueError(f"section underfill {i} {remaining()}")
        for line, dur, gap in slots:
            events.append((pos, pos + dur, pos + dur + gap, i, line))
            pos += dur + gap
    return events


def stamp(t):
    return f"00:{t // 600:02}:{t // 10 % 60:02},{t % 10}00"


def encode(root, out, n, events, cloud=False):
    from . import motion

    subs = []
    details = []

    def subtitle(start, stop, text):
        subs.append(f"{len(subs) + 1}\n{stamp(start)} --> {stamp(stop)}\n{text}\n")

    with wave.open(str(root / "speech.wav"), "wb") as wav:
        wav.setparams((1, 2, RATE, 0, "NONE", ""))
        prior = -1
        reveal = False
        for s, t, end, i, line in events:
            data = (root / key(line)).read_bytes()
            inspect_clip(data)
            if not any(data) or len(data) > (t - s) * UNIT * 2:
                raise ValueError("invalid speech")
            wav.writeframes(motion.score(data, s, t, end, i, i != prior, reveal))
            prior = i
            reveal = end - t >= 40
            practice = end - t >= 40
            caption = (
                "Listen closely"
                if line.hidden
                else f"{line.text}   {line.phrase.pinyin}\n{line.phrase.gloss}"
                if line.phrase
                else line.text
            )
            subtitle(s, t, caption)
            if practice:
                subtitle(t, end, "Your turn")
            details.append(
                {
                    "section": TITLES[i],
                    "start": s / 10,
                    "speech_end": t / 10,
                    "pause": (end - t) / 10,
                    "direction": line.style,
                    "spoken": line.text,
                    "speaker": "zm_yunxi"
                    if line.phrase
                    else line.speaker
                    if cloud
                    else "en_US-joe-medium",
                    "hidden": line.hidden,
                }
            )
    (out / "lesson.srt").write_text("\n".join(subs), encoding="utf8")
    (out / "script.json").write_text(json.dumps(details, ensure_ascii=False, indent=2))
    motion.render(root, out, n, events, key, cloud, mastering(root / "speech.wav"))
    streams = json.loads(
        subprocess.check_output(
            [
                "ffprobe",
                "-v",
                "error",
                "-show_streams",
                "-of",
                "json",
                str(out / "lesson.mp4"),
            ]
        )
    )["streams"]
    if sorted(x["codec_name"] for x in streams) != ["aac", "h264", "mov_text"] or any(
        abs(float(x["duration"]) - 600) > 0.05
        for x in streams
        if x["codec_type"] != "subtitle"
    ):
        raise ValueError("invalid media")


def render_directed(out, n, copy, source, trace):
    lesson = course()[n - 1]
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        blocks = lesson_script(n, copy)
        cloud = prepare(root, n, blocks)
        if cloud:
            try:
                events = fit(blocks, n, root)
            except ValueError:
                trace.append("aura_timing_fallback")
                for block in blocks:
                    for line in block:
                        if not line.phrase:
                            (root / key(line)).unlink(missing_ok=True)
                cloud = prepare(root, n, blocks, cloud=False)
        if not cloud:
            try:
                events = fit(blocks, n, root)
            except ValueError:
                if source == "local":
                    raise
                source = "local"
                trace.append("timing_rejected")
                blocks = lesson_script(n, local_copy(n))
                prepare(root, n, blocks, cloud=False)
                events = fit(blocks, n, root)
        out.mkdir()
        encode(root, out, n, events, cloud)
        verify(out, root, events, key, stamp)
    turns = sum(e - t >= 40 for s, t, e, i, l in events)
    if turns < 20 or events[-1][2] != 6000:
        raise ValueError("lesson acceptance")
    info = {
        "lesson": lesson.lesson_id,
        "title": f"{CHANNEL} | Lesson {n} | {lesson.topic}",
        "description": f"Practice {lesson.topic} with {turns} speaking turns.",
        "voice": "directed",
        "speakers": ["orpheus", "luna", "zm_yunxi"]
        if cloud
        else ["en_US-joe-medium", "zm_yunxi"],
        "status": "needs_approval",
        "sha256": hashlib.sha256((out / "lesson.mp4").read_bytes()).hexdigest(),
    }
    (out / "review.json").write_text(json.dumps(info, indent=2))
    return source
