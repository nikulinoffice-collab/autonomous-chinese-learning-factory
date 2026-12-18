"""Install only the two pinned public voice resources. No API key."""

import hashlib
import os
import time
import urllib.request
from pathlib import Path

base = "https://huggingface.co/rhasspy/piper-voices/resolve/main/en/en_US/joe/medium/"
dest = Path(os.getenv("PIPER_MODEL", "/opt/joe/en_US-joe-medium.onnx"))
dest.parent.mkdir(exist_ok=True, parents=True)
for path, expected in (
    (dest, "abf4b998e34045cbd00eaf050de2de620f81ded6eb8b85a24b022a1c2b3f08d2"),
    (
        Path(str(dest) + ".json"),
        "9b91a652090ffa8a49e36569afa9acc8ead2b3a22a950e8e6ca11914f3e85d56",
    ),
):
    for attempt in range(3):
        try:
            with urllib.request.urlopen(base + path.name, timeout=120) as source:
                data = source.read(75000000)
            if hashlib.sha256(data).hexdigest() != expected:
                raise ValueError("model digest")
            path.write_bytes(data)
            break
        except OSError:
            if attempt == 2:
                raise
            time.sleep(3)
