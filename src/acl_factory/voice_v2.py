"""Neural English speech. Isolate model memory from rendering."""

import json
import os
import re
import sys
from pathlib import Path

import numpy as np
import onnxruntime as ort
from piper import PiperConfig, PiperVoice, SynthesisConfig

from .studio import RATE

PROFILES = {
    "welcome": (0.95, 0.65, 0.035),
    "title": (1.08, 0.46, -0.02),
    "explain": (1.04, 0.45, -0.01),
    "question": (1.01, 0.58, 0.035),
    "story": (0.99, 0.62, 0.01),
    "coach": (1.02, 0.52, 0.015),
    "answer": (1.06, 0.46, -0.018),
    "praise": (0.95, 0.63, 0.04),
}


def load_engine():
    path = os.environ.get("PIPER_MODEL", "/opt/joe/en_US-joe-medium.onnx")
    ort.disable_telemetry_events()
    opts = ort.SessionOptions()
    opts.intra_op_num_threads = 1
    opts.inter_op_num_threads = 1
    opts.enable_cpu_mem_arena = False
    opts.enable_mem_pattern = False
    return PiperVoice(
        ort.InferenceSession(path, opts, providers=["CPUExecutionProvider"]),
        PiperConfig.from_dict(json.loads(Path(path + ".json").read_text())),
    )


def direction(text, style):
    length, noise, lift = PROFILES[style]
    words = re.findall(r"[a-z']+", text.lower())
    question = text.endswith("?")
    if question:
        lift = 0.037
    if len(words) > 10:
        length *= 0.97
    if style in ("answer", "title") or "slow" in words:
        length *= 1.045
    elif style == "coach" and len(words) <= 5:
        length *= 1.035
    # Prefer the teaching cue, then the last content word. Approximate
    # its vowel nucleus by syllable weights, refined against speech energy.
    cues = {
        "first",
        "second",
        "remember",
        "repeat",
        "listen",
        "speak",
        "pitch",
        "slowly",
        "perfect",
        "excellent",
        "homework",
        "challenge",
        "lesson",
        "welcome",
        "again",
        "try",
        "voice",
        "great",
        "louder",
        "ready",
    }
    weights = [max(1, len(re.findall("[aeiouy]+", w))) for w in words]
    focus = next((i for i, w in enumerate(words) if w in cues), len(words) - 1)
    center = (
        (sum(weights[:focus]) + weights[focus] * 0.55) / sum(weights) if words else 0.5
    )
    wh = words and words[0] in {"what", "where", "when", "why", "how", "who", "which"}
    slope = 0.052 if question and not wh else -0.028 if question else -0.045
    return length, noise, lift, center, slope


def speech(engine, text, style):
    result = []
    for sentence in re.split(r"(?<=[.?!])\s+", text):
        if result:
            result.append(
                bytes(
                    2
                    * int(
                        RATE
                        * (0.54 if style in ("title", "welcome", "explain") else 0.38)
                    )
                )
            )
        # Keep natural phrases intact. Split long clauses only at punctuation.
        clauses = (
            re.split(r"(?<=[,;])\s+", sentence)
            if len(sentence.split()) > 14
            else [sentence]
        )
        for j, clause in enumerate(clauses):
            if j:
                result.append(bytes(2 * int(RATE * 0.22)))
            result.append(piece(engine, clause, style))
    return b"".join(result)


def piece(engine, text, style):
    length, noise, lift, center, slope = direction(text, style)
    config = SynthesisConfig(length_scale=length, noise_scale=noise, noise_w_scale=0.29)
    x = np.concatenate(
        [c.audio_float_array for c in engine.synthesize(text, syn_config=config)]
    )
    idx = np.flatnonzero(np.abs(x) > 0.008)
    if len(idx) < 100 or not np.isfinite(x).all():
        raise ValueError("empty narration")
    x = x[max(0, idx[0] - 900) : idx[-1] + 1700]
    t = np.linspace(0, 1, len(x))
    # A gentle rise for questions, a falling cadence for an explanation. English only.
    energy = np.mean(x[: len(x) // 220 * 220].reshape(-1, 220) ** 2, axis=1)
    times = np.linspace(0, 1, len(energy))
    peak = times[np.argmax(energy * np.exp(-0.5 * ((times - center) / 0.085) ** 2))]
    accent = np.exp(-0.5 * ((t - peak) / min(0.14, 3100 / len(x))) ** 2)
    x = x * (1 + (0.20 if style in ("praise", "welcome", "coach") else 0.13) * accent)
    contour = (
        1
        + 0.016 * accent
        + lift * np.sin(np.pi * t)
        + slope * np.clip((t - 0.72) / 0.28, 0, 1)
    )
    grid = np.cumsum(RATE / engine.config.sample_rate / contour)
    y = np.interp(np.arange(grid[-1]), grid, x)
    y *= min(0.108 / np.sqrt(np.mean(y * y)), 0.89 / max(abs(y.max()), abs(y.min())))
    y[:160] *= np.linspace(0, 1, 160)
    y[-300:] *= np.linspace(1, 0, 300)
    return (y * 32767).astype("<i2").tobytes()


def main(root):
    engine = load_engine()
    for filename, (text, style) in json.loads(
        (root / "input.json").read_text()
    ).items():
        (root / filename).write_bytes(speech(engine, text, style))


if __name__ == "__main__":
    main(Path(sys.argv[1]))
