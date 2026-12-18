"""Isolated local Mandarin synthesis. Input belongs to one approved job."""

import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path


def path_for(root, text):
    return root / (hashlib.sha256(text.encode()).hexdigest() + ".zh")


def prepare_audio(root, blocks):
    lines = {
        x.text: x.phrase.pinyin
        for b in blocks
        for x in b
        if x.phrase and not path_for(root, x.text).exists()
    }
    if lines:
        (root / "mandarin.json").write_text(json.dumps(lines))
        subprocess.run(
            [sys.executable, "-m", "acl_factory.yunxi", str(root)],
            check=True,
            timeout=360,
        )

    def speak(lang, text, slow):
        data = path_for(root, text).read_bytes()
        if not slow:
            return data
        return subprocess.check_output(
            [
                "ffmpeg",
                "-v",
                "error",
                "-f",
                "s16le",
                "-ar",
                "24000",
                "-ac",
                "1",
                "-i",
                "-",
                "-af",
                "atempo=0.82",
                "-f",
                "s16le",
                "-",
            ],
            input=data,
            timeout=15,
        )

    return speak


def tokens(py, vocab):
    from misaki.transcription import pinyin_to_ipa
    from pypinyin.contrib.tone_convert import to_normal

    syllables = py.split()
    tones = [
        next(
            (
                i
                for i, marks in enumerate(("āēīōūǖ", "áéíóúǘ", "ǎěǐǒǔǚ", "àèìòùǜ"), 1)
                if set(s) & set(marks)
            ),
            5,
        )
        for s in syllables
    ]
    for i in range(len(tones) - 1):
        if tones[i] == tones[i + 1] == 3:
            tones[i] = 2
        if syllables[i] == "bù" and tones[i + 1] == 4:
            tones[i] = 2
        if syllables[i] == "yī" and tones[i + 1] != 5:
            tones[i] = 2 if tones[i + 1] == 4 else 4
    ipa = "".join(
        "".join(pinyin_to_ipa(to_normal(s) + str(t))[0])
        for s, t in zip(syllables, tones, strict=True)
    )
    for src, dst in [
        ("˧˩˧", "↓"),
        ("˧˥", "↗"),
        ("˥˩", "↘"),
        ("˥", "→"),
        ("ɻ̩", "ɨ"),
        ("ɹ̩", "ɨ"),
        ("̯", ""),
    ]:
        ipa = ipa.replace(src, dst)
    return [vocab[c] for c in ipa + "."]


def engine(assets):
    import onnxruntime as ort

    ort.disable_telemetry_events()
    opts = ort.SessionOptions()
    opts.intra_op_num_threads = 1
    opts.inter_op_num_threads = 1
    opts.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_BASIC
    opts.enable_cpu_mem_arena = False
    opts.enable_mem_pattern = False
    return ort.InferenceSession(
        str(assets / "q.onnx"), opts, providers=["CPUExecutionProvider"]
    )


def main(root):
    import numpy as np

    assets = Path(os.getenv("MANDARIN_ASSETS", "/opt/mandarin"))
    vocab = json.loads((assets / "tokenizer.json").read_text())["model"]["vocab"]
    voice = np.fromfile(assets / "zm_yunxi.bin", np.float32).reshape(-1, 256)
    model = engine(assets)
    for z, py in json.loads((root / "mandarin.json").read_text()).items():
        ids = tokens(py, vocab)
        x = model.run(
            None,
            {
                "input_ids": np.array([[0, *ids, 0]], np.int64),
                "style": voice[len(ids) : len(ids) + 1],
                "speed": np.array([0.89], np.float32),
            },
        )[0].flatten()
        active = np.where(abs(x) > 0.006)[0]
        if len(active) < 300 or not np.isfinite(x).all():
            raise ValueError("silent Mandarin")
        x = x[max(0, active[0] - 2160) : active[-1] + 3840]
        x[:240] *= np.linspace(0, 1, 240)
        x[-480:] *= np.linspace(1, 0, 480)
        x *= min(0.105 / np.sqrt(np.mean(x * x)), 0.83 / max(abs(x)))
        path_for(root, z).write_bytes((x * 32767).astype("<i2").tobytes())


if __name__ == "__main__":
    main(Path(sys.argv[1]))
