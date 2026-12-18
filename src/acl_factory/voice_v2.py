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
    opts = ort.SessionOptions()
    opts.intra_op_num_threads = 1
    opts.inter_op_num_threads = 1
    opts.enable_cpu_mem_arena = False
    opts.enable_mem_pattern = False
    return PiperVoice(
        ort.InferenceSession(path, opts, providers=["CPUExecutionProvider"]),
        PiperConfig.from_dict(json.loads(Path(path + ".json").read_text())),
    )


def speech(engine, text, style):
    length, noise, lift = PROFILES[style]
    config = SynthesisConfig(length_scale=length, noise_scale=noise, noise_w_scale=0.32)
    result = []
    for sentence in re.split(r"(?<=[.?!])\s+", text):
        words = sentence.split()
        while len(words) > 14:
            cut = next(
                (
                    i + 1
                    for i in range(10, 4, -1)
                    if words[i].endswith(",")
                    or words[i + 1] in ("and", "before", "when", "then", "that")
                ),
                9,
            )
            result.extend(
                [
                    piece(engine, " ".join(words[:cut]), config, lift),
                    bytes(2 * RATE // 5),
                ]
            )
            words = words[cut:]
        result.extend([piece(engine, " ".join(words), config, lift), bytes(RATE)])
    return b"".join(result[:-1])


def piece(engine, text, config, lift):
    x = np.concatenate(
        [c.audio_float_array for c in engine.synthesize(text, syn_config=config)]
    )
    idx = np.flatnonzero(np.abs(x) > 0.008)
    if len(idx) < 100 or not np.isfinite(x).all():
        raise ValueError("empty narration")
    x = x[max(0, idx[0] - 900) : idx[-1] + 1700]
    t = np.linspace(0, 1, len(x))
    # A gentle rise for questions, a falling cadence for an explanation. English only.
    slope = 0.065 if text.endswith("?") else -0.035
    contour = 1 + lift * np.sin(np.pi * t) + slope * np.clip((t - 0.72) / 0.28, 0, 1)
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
