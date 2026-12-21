import hashlib
import json
import subprocess
import tempfile
import wave
from pathlib import Path

from . import aura
from .audio_qc import contour_error, inspect_clip, mastering, verify
from .lesson_v2 import CHANNEL, ENDS, TITLES, lesson_script
from .pathway import lesson_at
from .script_qa import evidence
from .studio import RATE

UNIT = RATE // 10


def key(line):
    return (
        hashlib.sha256((line.speaker + line.style + line.text).encode()).hexdigest()
        + ".pcm"
    )


def prepare(root, n, blocks, *, cloud=True):
    from .recovery import current, digest
    from .yunxi import path_for, prepare_audio

    if not cloud:
        raise ValueError("voice profile")
    job = current.get()
    chinese = {
        line.text: line.phrase.pinyin
        for block in blocks
        for line in block
        if line.phrase
    }
    missing = {}
    if job:
        job.mark("yunxi")
        for text, py in chinese.items():
            cache = "pcm-" + digest(("yunxi/" + text + "/" + py).encode())
            saved = job.load(cache)
            if saved is None:
                missing[text] = cache
            else:
                inspect_clip(saved)
                path_for(root, text).write_bytes(saved)

    def persist(text):
        data = path_for(root, text).read_bytes()
        inspect_clip(data)
        job.save(missing[text], data)
        missing.pop(text)
        job.progress(len(chinese) - len(missing), len(chinese))

    if job:
        job.progress(len(chinese) - len(missing), len(chinese))
    speak = prepare_audio(root, blocks, persist) if job else prepare_audio(root, blocks)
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
    if job:
        job.mark("aura")
    clips = aura.synthesize([(v.speaker, v.text) for v in inputs.values()])
    for filename, v in inputs.items():
        (root / filename).write_bytes(clips[v.speaker, v.text])
    return True


def estimate(blocks):
    # Reject impossible schedules before reserving TTS. Exact PCM durations govern fit.
    for i, block in enumerate(blocks):
        floor = sum(
            (max(0.35, len(x.text) * 0.20) if x.phrase else len(x.text.split()) / 4.0)
            + (4 if x.gap >= 4 else 0.6)
            for x in block
            if not x.optional
        )
        if floor > ENDS[i] - (ENDS[i - 1] if i else 0):
            raise ValueError(f"timing estimate {i}")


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
        if remaining() < 0 and i in (0, 2, 7):
            # Preserve prompts and response time. Only tighten short transitions.
            for x in slots[:-1]:
                if x[2] < 40:
                    x[2] = max(5, x[2] + remaining())
        if remaining() < 0:
            raise ValueError(f"section overflow {i} {remaining()}")
        # Retain a spoken voice even for brief intros/outros on faster TTS engines.
        ordinary_cap = 30
        if i in (0, 1, 11) and remaining() > sum(30 - x[2] for x in slots):
            ordinary_cap = 38

        def cap(slot):
            if slot[0].echo == 1:
                return 10
            return 80 if slot[2] >= 40 else ordinary_cap

        while remaining() > 0:
            for x in slots:
                if not remaining():
                    break
                if x[2] < cap(x):
                    x[2] += 1
            if all(x[2] >= cap(x) for x in slots):
                break
        # Small deficits can be absorbed as extra thinking time, within a hard cap.
        if 0 < remaining() <= 20:
            for x in reversed(slots):
                if x[2] >= 40:
                    x[2] += min(remaining(), 10)
        if 0 < remaining() <= 12 and i in (0, 2):
            slots[-1][2] += remaining()
        if remaining():
            raise ValueError(f"section underfill {i} {remaining()}")
        for line, dur, gap in slots:
            events.append((pos, pos + dur, pos + dur + gap, i, line))
            pos += dur + gap
    return events


def stamp(t):
    return f"00:{t // 600:02}:{t // 10 % 60:02},{t % 10}00"


def check_captions(expected, actual):
    def records(s):
        return [
            tuple(x.strip() for x in cue.splitlines()[1:])
            for cue in s.replace("\r", "").strip().split("\n\n")
        ]

    if not expected.strip() or records(expected) != records(actual):
        raise ValueError("embedded subtitle drift")


def encode(root, out, n, events, cloud=True):
    if not cloud:
        raise ValueError("voice profile")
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
                    "speaker": "zm_yunxi" if line.phrase else line.speaker,
                    "hidden": line.hidden,
                }
            )
    (out / "lesson.srt").write_text("\n".join(subs), encoding="utf8")
    (out / "script.json").write_text(json.dumps(details, ensure_ascii=False, indent=2))
    motion.render(root, out, n, events, key, cloud, mastering(root / "speech.wav"))
    embedded = subprocess.check_output(
        [
            "ffmpeg",
            "-v",
            "error",
            "-i",
            str(out / "lesson.mp4"),
            "-map",
            "0:s:0",
            "-f",
            "srt",
            "pipe:1",
        ],
        timeout=30,
    ).decode("utf8")
    check_captions((out / "lesson.srt").read_text(), embedded)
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
            ],
            timeout=30,
        )
    )["streams"]
    expected = json.loads((out / "motion.json").read_text())["resolution"]
    if [
        [x.get("width"), x.get("height")] for x in streams if x["codec_type"] == "video"
    ] != [expected]:
        raise ValueError("resolution mismatch")
    if sorted(x["codec_name"] for x in streams) != ["aac", "h264", "mov_text"] or any(
        abs(float(x["duration"]) - 600) > 0.05
        for x in streams
        if x["codec_type"] != "subtitle"
    ):
        raise ValueError("invalid media")


def render_directed(out, n, copy, source, trace, *, paired=True):
    lesson = lesson_at(n)
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        blocks = lesson_script(n, copy, paired=paired)
        from .art import register
        from .recovery import current

        estimate(blocks)
        register(copy)
        cloud = prepare(root, n, blocks)
        if not cloud:
            raise ValueError("unapproved voices")
        if current.get():
            current.get().mark("timing")
        try:
            events = fit(blocks, n, root)
        except ValueError as exc:
            job = current.get()
            if (
                job
                and str(exc).split()[2:3] not in (["0"], ["2"])
                and str(exc).startswith(("section overflow ", "section underfill "))
            ):
                if (job.state.get("correction") or {}).get("attempt", 0) < 2:
                    job.call("timing", issue=str(exc))
                else:
                    job.stage = "timing_limit"
            raise
        report = evidence(n, events, copy, paired=paired)
        if current.get():
            current.get().mark("render")
        out.mkdir()
        (out / "teaching.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=2)
        )
        encode(root, out, n, events, cloud)
        if current.get():
            current.get().mark("media_check")
        verify(out, root, events, key, stamp)
    turns = sum(e - t >= 40 for s, t, e, i, l in events)
    if turns < 20 or events[-1][2] != 6000:
        raise ValueError("lesson acceptance")
    info = {
        "lesson": lesson.lesson_id,
        "title": f"{CHANNEL} | Lesson {n} | {report['topic']}",
        "description": f"Practice {report['topic']} with {turns} speaking turns.",
        "voice": "directed",
        "speakers": ["orpheus", "luna", "zm_yunxi"],
        "status": "needs_approval",
        "sha256": hashlib.sha256((out / "lesson.mp4").read_bytes()).hexdigest(),
    }
    (out / "review.json").write_text(json.dumps(info, indent=2))
    return source
