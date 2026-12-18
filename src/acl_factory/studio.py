"""Offline studio. Time units are tenths of a second."""

import argparse
import ctypes as c
import hashlib
import json
import math
import subprocess
import wave
from functools import lru_cache
from pathlib import Path

from .curriculum import select_lesson

RATE = 24000
BLOCK = RATE // 10
SECTIONS = (
    "Meet the challenge",
    "Listen closely",
    "Shadow the voice",
    "From memory",
    "Take the lead",
    "Switch gears",
    "Final round",
    "One last try",
)


def course():
    lessons = []
    while lesson := select_lesson([x.lesson_id for x in lessons]):
        lessons.append(lesson)
    return lessons


def script(number):
    lessons = course()
    if not 1 <= number <= len(lessons):
        raise ValueError(number)
    lesson = lessons[number - 1]
    a, b = lesson.phrases
    past = [p for i in lesson.review for p in lessons[i - 1].phrases]
    scene = (
        "A panda runs the tea shop. Your tea is ready before you even order!"
        if number == 1
        else f"Today's challenge is {lesson.topic}. Can you beat the clock?"
    )
    prompts = [
        scene,
        "Listen for two expressions. Then try them without looking.",
        "Follow the pitch of each syllable. Start with",
        "Now compare that with",
        "Link the sounds smoothly. Try",
        "Keep the rhythm as you say",
    ]
    rows = []
    for i, count in enumerate((2, 4, 6, 8, 8, 6, 5, 1)):
        for j in range(count):
            k = len(rows)
            p = (a, b)[(j + (i % 2 if i >= 3 else 0)) % 2]
            if i == 5 and j < len(past):
                p = past[j]
            if i == 6 and j < len(past[6:]):
                p = past[6 + j]
            gloss = p.gloss.split(" /")[0]
            if k < 2:
                cue = prompts[k]
            elif k < 6:
                cue = prompts[k] + " " + gloss + "."
            elif i == 2:
                cue = (
                    "Echo this slowly.",
                    "Match my speed.",
                    "Say it again, eyes closed.",
                )[j // 2]
            elif i == 4 and number == 1:
                cue = (
                    "Your tea arrives. Thank the panda.",
                    "A friend walks in. Greet them.",
                    "Free cookies! Show your gratitude.",
                    "The manager waves. Say hello.",
                    "You get a refill. Thank your host.",
                    "A new guest arrives. Greet them.",
                    "A stranger finds your hat. Thank them.",
                    "Meet the chef. Say hello.",
                )[j]
            elif i == 7:
                cue = "Today, teach a friend this one. Say " + gloss + "."
            else:
                cue = (
                    (
                        "How do you say",
                        "Your turn. Say",
                        "Give me the Mandarin for",
                        "Imagine texting a friend. Say",
                        "Try this without help. Say",
                        "Quick response. Say",
                        "One more time. Say",
                        "Last challenge. Say",
                    )[j]
                    + " "
                    + gloss
                    + "."
                )
            rows.append((i, cue, p))
    return rows


def preview_voice():
    import espeakng_loader as e

    lib = e.load_library()
    rate = lib.espeak_Initialize(2, 0, str(Path(e.get_data_path()).parent).encode(), 0)
    if rate <= 0:
        raise RuntimeError("speech engine unavailable")
    chunks = []

    @c.CFUNCTYPE(c.c_int, c.c_void_p, c.c_int, c.c_void_p)
    def collect(data, length, events):
        if data and length:
            chunks.append(c.string_at(data, 2 * length))
        return 0

    def speak(lang, text, slow):
        chunks.clear()
        lib.espeak_SetSynthCallback(collect)
        if lib.espeak_SetVoiceByName(b"cmn" if lang == "z" else b"en-us"):
            raise RuntimeError("missing voice")
        lib.espeak_SetParameter(1, 120 if slow else 155, 0)
        data = text.encode()
        if lib.espeak_Synth(data, c.c_size_t(len(data) + 1), 0, 1, 0, 1, None, None):
            raise RuntimeError("synthesis failed")
        return subprocess.check_output(
            [
                "ffmpeg",
                "-v",
                "error",
                "-f",
                "s16le",
                "-ar",
                str(rate),
                "-i",
                "-",
                "-ar",
                str(RATE),
                "-f",
                "s16le",
                "-",
            ],
            input=b"".join(chunks),
        )

    return speak


def recorded_voice(number, root=None):
    """Load one Kokoro lesson. Never mix a missing clip with a draft voice."""
    root = Path(root) if root else Path(__file__).resolve().parent / "voicepack"
    path = root / f"{number:02}.opus"
    meta = json.loads(path.with_suffix(".json").read_text(encoding="utf-8"))
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != meta["sha256"]:
        raise ValueError("voice pack integrity")
    pcm = subprocess.check_output(
        ["ffmpeg", "-v", "error", "-xerror", "-i", "-", "-ar", str(RATE),
         "-ac", "1", "-f", "s16le", "-"], input=data, timeout=30
    )

    def speak(lang, text, slow):
        offset, size = meta["clips"][text]
        if offset < 0 or size < 8000 or (offset | size) % 2 or offset + size > len(pcm):
            raise ValueError("voice clip boundary")
        clip = pcm[offset:offset+size]
        if slow:
            clip = subprocess.check_output(
                ["ffmpeg", "-v", "error", "-f", "s16le", "-ar", str(RATE), "-ac", "1",
                 "-i", "-", "-af", "atempo=0.82", "-f", "s16le", "-"],
                input=clip, timeout=15
            )
        return clip

    return speak


def kokoro_voice():
    import numpy as np
    from kokoro import KPipeline

    engines = {lang: KPipeline(lang_code=lang) for lang in ("a", "z")}

    def speak(lang, text, slow):
        parts = engines[lang](
            text,
            voice="am_michael" if lang == "a" else "zm_yunxi",
            speed=0.8 if slow else 1.0,
        )
        return b"".join(
            (np.clip(audio.cpu().numpy(), -1, 1) * 32767).astype("<i2").tobytes()
            for _, _, audio in parts
        )

    return speak


def timeline(rows, speak):
    for k, (section, cue, phrase) in enumerate(rows):
        start = k * 150
        end = start + 150
        early = section < 3
        en = speak("a", cue, False)
        zh = speak("z", phrase.hanzi, section == 2 and k < 8)
        if not any(en) or not any(zh):
            raise ValueError("silent voice")
        prompt = max(30, math.ceil(len(en) / (2 * BLOCK)) + 3)
        response = max(25, math.ceil(len(zh) / (2 * BLOCK)) + 2)
        if prompt + response + 50 > 150:
            raise ValueError(f"speech overflow at {k}")
        yield start, start + prompt, section, cue, None, en
        pos = start + prompt
        if early:
            yield pos, pos + response, section, "Listen", phrase, zh
            pos += response
        yield pos, pos + 50, section, "Your turn", phrase if early else None, b""
        yield pos + 50, end, section, "Check your answer", phrase, zh


def stamp(t):
    return f"00:{t // 600:02}:{t // 10 % 60:02},{t % 10}00"


def card(path, section, label, phrase, start, number, preview):
    from PIL import Image, ImageDraw, ImageFont

    img = Image.new("RGB", (1280, 720), "#10243b")
    d = ImageDraw.Draw(img)
    mint = "#65e3c2"
    ivory = "#fff6e3"

    def line(y, text, size, color=ivory):
        while size > 16:
            font = ImageFont.truetype("NotoSansCJK-Regular.ttc", size, index=2)
            if d.textlength(text, font=font) < 1160:
                break
            size -= 2
        d.text((640, y), text, color, font=font, anchor="mm")

    line(
        65,
        f"MANDARIN    /    {number:02}      •      {SECTIONS[section].upper()}",
        28,
        mint,
    )
    d.rounded_rectangle((45, 130, 1235, 585), 42, fill="#193650")
    if phrase:
        line(180, label, 30, mint)
        line(302, phrase.hanzi, 115)
        line(432, phrase.pinyin, 55, "#ffc16f")
        line(527, phrase.gloss, 36)
    else:
        line(350, label, 68)
    line(
        640,
        ("DRAFT    •    " if preview else "") + f"{start // 150 + 1:02}   /   40",
        23,
    )
    d.rectangle((0, 708, 1280 * (start + 1) // 6000, 720), fill=mint)
    img.save(path)


def render(out, number, voice, *, rows=None):
    import tempfile

    out = Path(out)
    out.mkdir(parents=True, exist_ok=False)
    if voice == "recorded":
        engine = recorded_voice(number)
    elif voice == "draft":
        engine = preview_voice()
    elif voice == "kokoro":
        engine = kokoro_voice()
    else:
        raise ValueError("voice")
    speak = lru_cache(None)(engine)
    frames, subtitles = [], []
    with (
        tempfile.TemporaryDirectory(dir=out) as tmp,
        wave.open(str(out / "speech.wav"), "wb") as wav,
    ):
        wav.setparams((1, 2, RATE, 0, "NONE", ""))
        for n, (s, t, i, label, p, data) in enumerate(
            timeline(rows if rows is not None else script(number), speak), 1
        ):
            file = Path(tmp) / f"{n}.png"
            card(file, i, label, p, s, number, voice == "draft")
            if n == 2:
                (out / "cover.png").write_bytes(file.read_bytes())
            frames.extend([f"file {file.name}", f"duration {(t - s) / 10}"])
            wav.writeframes(data.ljust((t - s) * BLOCK * 2, b"\0"))
            caption = f"{p.hanzi}   {p.pinyin}\n{p.gloss}" if p else label
            subtitles.append(f"{n}\n{stamp(s)} --> {stamp(t)}\n{caption}\n")
        wav.close()
        (out / "lesson.srt").write_text("\n".join(subtitles), encoding="utf8")
        (Path(tmp) / "cards").write_text("\n".join(frames + [frames[-2]]) + "\n")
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
                str(Path(tmp) / "cards"),
                "-i",
                str(out / "speech.wav"),
                "-vf",
                "fps=10",
                "-t",
                "600",
                "-c:v",
                "libx264",
                "-threads",
                "2",
                "-preset",
                "veryfast",
                "-pix_fmt",
                "yuv420p",
                "-c:a",
                "aac",
                "-b:a",
                "96k",
                "-movflags",
                "+faststart",
                str(out / "lesson.mp4"),
            ],
            check=True,
        )
    (out / "speech.wav").unlink()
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
        abs(float(x["duration"]) - 600) > 0.1 for x in streams
    ):
        raise ValueError("invalid media")
    lesson = course()[number - 1]
    info = {
        "lesson": lesson.lesson_id,
        "title": f"Mandarin {number:02} | {lesson.topic}",
        "description": "Practice aloud: " + ", ".join(p.gloss for p in lesson.phrases),
        "voice": voice,
        "speakers": ["am_michael", "zm_yunxi"] if voice != "draft" else ["eSpeak NG"],
        "status": "needs_approval",
        "sha256": hashlib.sha256((out / "lesson.mp4").read_bytes()).hexdigest(),
    }
    (out / "review.json").write_text(json.dumps(info, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("number", type=int)
    parser.add_argument("out")
    parser.add_argument("--voice", choices=["draft", "kokoro", "recorded"], default="draft")
    args = parser.parse_args()
    render(args.out, args.number, args.voice)
