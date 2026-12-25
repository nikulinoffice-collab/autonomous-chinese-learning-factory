"""Isolated local Mandarin synthesis. Input belongs to one approved job."""

import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path


def path_for(root, text):
    return root / (hashlib.sha256(text.encode()).hexdigest() + ".zh")


def script(blocks):
    """{characters: [reading, the same characters with commas and an end mark, which voice and how fast, for written lessons]}"""
    from .punctuation import shown

    out = {}
    for x in (x for b in blocks for x in b if x.phrase):
        text = shown(x.phrase) if hasattr(x.phrase, "hanzi") else x.text
        # A word that is also a whole sentence keeps the calm reading of the word.
        if x.text not in out or len(text) < len(out[x.text][1]):
            out[x.text] = [x.phrase.pinyin, text, *([x.woman, x.pace] if getattr(x, "pace", 0) else [])]
    return out


def prepare_audio(root, blocks, checkpoint=None):
    lines = {
        z: row for z, row in script(blocks).items() if not path_for(root, z).exists()
    }
    if lines:
        (root / "mandarin.json").write_text(json.dumps(lines))
        # Tokenization and ONNX never need to occupy RAM simultaneously.
        command = [sys.executable, "-m", "acl_factory.yunxi", str(root)]
        subprocess.run(command + ["tokens"], check=True, timeout=60)
        for index, z in enumerate(lines):
            env = os.environ.copy()
            env.update(MALLOC_MMAP_THRESHOLD_="65536", MALLOC_TRIM_THRESHOLD_="65536")
            subprocess.run(command + [str(index)], check=True, timeout=90, env=env)
            if checkpoint:
                checkpoint(z)

    def speak(lang, text, slow, tempo=0.82):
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
                f"atempo={tempo}",
                "-f",
                "s16le",
                "-",
            ],
            input=data,
            timeout=15,
        )

    return speak


MARKS = {"，": ",", "？": "?", "！": "!", "。": "."}


def tokens(py, vocab, z="", text=""):
    """Each clause has its own tones: a pause keeps 好 low in 你好，你好吗."""
    from .punctuation import clauses

    syllables, parts, out, at = py.split(), clauses(text), [], 0
    if "".join(part for part, _ in parts) != z or len(syllables) != len(z):
        return sounds(py, vocab, z) + [vocab["."]]
    for part, mark in parts:
        said = " ".join(syllables[at : at + len(part)])
        out += sounds(said, vocab, part) + [vocab.get(MARKS[mark], vocab["."])]
        at += len(part)
    return out


def sounds(py, vocab, z=""):
    from misaki.transcription import pinyin_to_ipa
    from pypinyin.contrib.tone_convert import to_normal

    from .tones import pronounced

    syllables = py.split()
    tones = pronounced(py, z)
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
    return [vocab[c] for c in ipa]


def engine(assets, mode=None):
    import onnxruntime as ort

    ort.disable_telemetry_events()
    opts = ort.SessionOptions()
    opts.intra_op_num_threads = 1
    opts.inter_op_num_threads = 1
    if mode is None:
        mode = (assets / "profile").read_text().strip()
    if mode not in ("basic", "stream"):
        raise ValueError("unknown Yunxi profile")
    opts.graph_optimization_level = (
        ort.GraphOptimizationLevel.ORT_DISABLE_ALL
        if mode == "stream"
        else ort.GraphOptimizationLevel.ORT_ENABLE_BASIC
    )
    opts.enable_cpu_mem_arena = False
    opts.enable_mem_pattern = False
    opts.add_session_config_entry("session.disable_prepacking", "1")
    return ort.InferenceSession(
        str(assets / "paged.onnx"), opts, providers=["CPUExecutionProvider"]
    )


def main(root, mode):

    assets = Path(os.getenv("MANDARIN_ASSETS", "/opt/mandarin"))
    inputs = root / "ids.json"
    if mode == "tokens":
        vocab = json.loads((assets / "tokenizer.json").read_text())["model"]["vocab"]
        inputs.write_text(
            json.dumps(
                [
                    (z, tokens(py, vocab, z, text), *who)
                    for z, (py, text, *who) in json.loads(
                        (root / "mandarin.json").read_text()
                    ).items()
                ]
            )
        )
        return
    import numpy as np

    z, ids, *who = json.loads(inputs.read_text())[int(mode)]
    voice = np.fromfile(assets / ("zf_xiaoxiao.bin" if who and who[0] else "zm_yunxi.bin"), np.float32).reshape(-1, 256)
    import resource

    print("MM17 Yunxi input", len(ids), "tokens", flush=True)
    model = engine(assets)
    print(
        "MM17 Yunxi loaded KiB",
        resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        flush=True,
    )

    def render():
        x = model.run(
            None,
            {
                "input_ids": np.array([[0, *ids, 0]], np.int64),
                "style": voice[len(ids) : len(ids) + 1],
                "speed": np.array([who[1] if who else 0.89], np.float32),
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

    render()
    print(
        "MM17 Yunxi peak KiB",
        resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        flush=True,
    )


if __name__ == "__main__":
    main(Path(sys.argv[1]), sys.argv[2])
