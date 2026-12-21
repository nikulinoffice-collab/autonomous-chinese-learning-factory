"""Build only. Externalize weights without changing tensors or graph operators."""

import os
from pathlib import Path

import onnx

assets = Path(os.environ.get("MANDARIN_ASSETS", "/opt/mandarin"))
model = onnx.load(assets / "q.onnx")
# Keep small shape constants inline, page the large weight tensors from disk.
onnx.save_model(
    model,
    str(assets / "paged.onnx"),
    save_as_external_data=True,
    all_tensors_to_one_file=True,
    location="yunxi.weights",
    size_threshold=65536,
)
assert (assets / "yunxi.weights").stat().st_size > 10000000
onnx.checker.check_model(str(assets / "paged.onnx"))
