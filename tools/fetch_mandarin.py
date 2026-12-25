"""Install generic model resources, never course material."""

import hashlib
import os
import re
import tarfile
import time
import urllib.request
from pathlib import Path

dest = Path(os.environ.get("MANDARIN_ASSETS", "/opt/mandarin"))
dest.mkdir(parents=True, exist_ok=True)
base = "https://huggingface.co/onnx-community/Kokoro-82M-v1.0-ONNX/resolve/main/"
# Listens to every new Chinese recording, see hearing.py. Paraformer small from FunASR, 82 MB.
hear = "https://huggingface.co/csukuangfj/sherpa-onnx-paraformer-zh-small-2024-03-09/resolve/main/"
for url, filename, sha in [
    (hear + "model.int8.onnx", "hear.onnx", "3ef6c19369b912f7caf3cef8e545c5ccd1a33d9d7ec792a46668dc41c4b229ec"),
    (hear + "tokens.txt", "hear.txt", "4b2d964e18b9cf139b473003b6698fb2ed9a2a5ec55b93daa677b28f578897aa"),
    (
        base + "onnx/model_quantized.onnx",
        "q.onnx",
        "fbae9257e1e05ffc727e951ef9b9c98418e6d79f1c9b6b13bd59f5c9028a1478",
    ),
    (
        base + "voices/zm_yunxi.bin",
        "zm_yunxi.bin",
        "7243892fb4e560d47014090ddf010f8b8b790f3c6b029ff82b2ac06aa4e27c8b",
    ),
    (
        base + "tokenizer.json",
        "tokenizer.json",
        "77a02c8e164413299b4b4c403b14f8e0e1c1b727db4d46a09d6327b861060a34",
    ),
    (
        "https://registry.npmjs.org/hanzi-writer-data/-/hanzi-writer-data-2.0.1.tgz",
        "strokes.tgz",
        "72baf3d82b114e60d6e40ea05f24d2262a05cd39d544e2f322ba2fceb7beff15",
    ),
]:
    target = dest / filename
    for attempt in range(3):
        try:
            if (
                not target.exists()
                or hashlib.sha256(target.read_bytes()).hexdigest() != sha
            ):
                with urllib.request.urlopen(url, timeout=140) as response:
                    target.write_bytes(response.read(110000000))
            if hashlib.sha256(target.read_bytes()).hexdigest() != sha:
                raise ValueError(filename)
            break
        except OSError:
            if attempt == 2:
                raise
            time.sleep(3)
(dest / "strokes").mkdir(exist_ok=True)
with tarfile.open(dest / "strokes.tgz") as archive:
    for m in archive:
        if m.isfile() and re.fullmatch(r"package/[一-鿿]\.json", m.name):
            (dest / "strokes" / Path(m.name).name).write_bytes(
                archive.extractfile(m).read()
            )
