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
        while remaining() > 0:
            for x in slots:
                if not remaining():
                    break
                if x[2] < (80 if x[2] >= 40 else 30):
                    x[2] += 1
            if all(x[2] >= (80 if x[2] >= 40 else 30) for x in slots):
                break
        if remaining():
            raise ValueError(f"section underfill {i} {remaining()}")
        for line, dur, gap in slots:
            events.append((pos, pos + dur, pos + dur + gap, i, line))
            pos += dur + gap
    return events


def stamp(t):
    return f"00:{t // 600:02}:{t // 10 % 60:02},{t % 10}00"


def visual(path, n, i, t, line, practice):
    import textwrap

    from PIL import Image, ImageDraw, ImageFont

    im = Image.new("RGB", (1280, 720), "#0a2330")
    d = ImageDraw.Draw(im)
    cream = "#fff6de"
    gold = "#ffcc72"
    mint = "#82e4c1"

    def draw(x, y, s, size, color=cream, anchor="mm"):
        while True:
            font = ImageFont.truetype("NotoSansCJK-Regular.ttc", size, index=2)
            if d.textlength(s, font=font) < 1100 or size < 20:
                break
            size -= 2
        d.text((x, y), s, color, font=font, anchor=anchor)

    draw(66, 57, CHANNEL.upper(), 26, mint, "lm")
    draw(1214, 57, f"LESSON   {n:02}", 26, cream, "rm")
    d.rounded_rectangle((56, 116, 1224, 602), radius=42, fill="#14394a")
    draw(640, 177, TITLES[i].upper(), 25, gold)
    if line.hidden:
        draw(640, 350, "What did you hear?" if practice else "Listen closely", 64)
        draw(
            640,
            490,
            "Say the meaning in English" if practice else "No hints this time",
            30,
            mint,
        )
    elif line.phrase:
        draw(640, 303, line.phrase.hanzi, 104)
        draw(640, 433, line.phrase.pinyin, 51, gold)
        draw(640, 533, line.phrase.gloss, 36)
    else:
        lines = textwrap.wrap(line.text, 36, break_long_words=False)
        for j, s in enumerate(lines):
            draw(640, 366 + (j - (len(lines) - 1) / 2) * 68, s, 51)
    draw(
        640,
        656,
        "Your turn   •   Speak out loud" if practice else course()[n - 1].topic,
        29,
        mint,
    )
    d.rectangle((0, 706, 1280 * t / 6000, 720), fill=mint)
    im.save(path, compress_level=1)


def encode(root, out, n, events, cloud=False):
    cards = []
    subs = []
    details = []

    def frame(start, stop, section, line, practice=False):
        pic = root / f"card-{len(cards)}.png"
        visual(pic, n, section, start, line, practice)
        if not cards:
            (out / "cover.png").write_bytes(pic.read_bytes())
        cards.append((pic.name, stop - start))

    def subtitle(start, stop, text):
        subs.append(f"{len(subs) + 1}\n{stamp(start)} --> {stamp(stop)}\n{text}\n")

    with wave.open(str(root / "speech.wav"), "wb") as wav:
        wav.setparams((1, 2, RATE, 0, "NONE", ""))
        for s, t, end, i, line in events:
            data = (root / key(line)).read_bytes()
            inspect_clip(data)
            if not any(data) or len(data) > (t - s) * UNIT * 2:
                raise ValueError("invalid speech")
            wav.writeframes(data.ljust((end - s) * UNIT * 2, b"\0"))
            practice = end - t >= 40
            caption = (
                "Listen closely"
                if line.hidden
                else f"{line.text}   {line.phrase.pinyin}\n{line.phrase.gloss}"
                if line.phrase
                else line.text
            )
            subtitle(s, t, caption)
            frame(s, t if practice else end, i, line)
            if practice:
                subtitle(t, end, "Your turn")
                frame(t, end, i, line, True)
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
    manifest = []
    for j, (name, duration) in enumerate(cards):
        seconds = duration / 10 - (0.04 if j == len(cards) - 1 else 0)
        manifest.extend([f"file {name}", f"duration {seconds:.3f}"])
    manifest.append(f"file {cards[-1][0]}")
    (root / "cards").write_text("\n".join(manifest) + "\n")
    subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-f",
            "concat",
            "-threads",
            "1",
            "-i",
            str(root / "cards"),
            "-i",
            str(root / "speech.wav"),
            "-fps_mode",
            "vfr",
            "-c:v",
            "libx264",
            "-bf",
            "0",
            "-threads",
            "2",
            "-preset",
            "veryfast",
            "-pix_fmt",
            "yuv420p",
            "-af",
            mastering(root / "speech.wav"),
            "-ar",
            str(RATE),
            "-c:a",
            "aac",
            "-b:a",
            "96k",
            "-movflags",
            "+faststart",
            str(out / "lesson.mp4"),
        ],
        check=True,
        timeout=360,
    )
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
    if sorted(x["codec_name"] for x in streams) != ["aac", "h264"] or any(
        abs(float(x["duration"]) - 600) > 0.05 for x in streams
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
