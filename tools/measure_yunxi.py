"""Build-time memory calibration with a fixed, non-lesson phoneme vector."""

import json
import os
import resource
import subprocess
import sys
from pathlib import Path

from acl_factory.yunxi import engine

assets = Path(os.environ.get("MANDARIN_ASSETS", "/opt/mandarin"))


def probe(mode):
    import numpy as np

    vocab = json.loads((assets / "tokenizer.json").read_text())["model"]["vocab"]
    ids = [vocab[s] for s in "mamamamamamamamamamama."]
    style = np.fromfile(assets / "zm_yunxi.bin", np.float32).reshape(-1, 256)
    model = engine(assets, mode)
    loaded = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    x = model.run(
        None,
        {
            "input_ids": np.array([[0, *ids, 0]], np.int64),
            "speed": np.array([0.89], np.float32),
            "style": style[len(ids) : len(ids) + 1],
        },
    )[0]
    if x.size < 300 or not np.isfinite(x).all() or np.max(np.abs(x)) < 0.006:
        raise ValueError("invalid calibration signal")
    print(
        json.dumps(
            {
                "mode": mode,
                "load_kib": loaded,
                "peak_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                "samples": int(x.size),
            }
        )
    )


def calibrate():
    results = []
    for mode in ("basic", "stream"):
        env = os.environ.copy()
        if mode == "basic":
            env.pop("MALLOC_MMAP_THRESHOLD_", None)
            env.pop("MALLOC_TRIM_THRESHOLD_", None)
        proc = subprocess.run(
            [sys.executable, __file__, mode],
            timeout=120,
            capture_output=True,
            env=env,
            check=False,
        )
        if proc.returncode:
            print("MM17 calibration failed", mode, proc.returncode, flush=True)
            continue
        result = json.loads(proc.stdout)
        print("MM17 calibration", result, flush=True)
        results.append(result)
    if not results:
        raise RuntimeError("no valid inference profile")
    if len(results) == 2 and abs(results[0]["samples"] - results[1]["samples"]) > 600:
        raise RuntimeError("duration drift")
    best = min(results, key=lambda r: r["peak_kib"])
    (assets / "profile").write_text(best["mode"])
    print("MM17 selected", best["mode"], flush=True)


if __name__ == "__main__":
    if len(sys.argv) > 1:
        probe(sys.argv[1])
    else:
        calibrate()
