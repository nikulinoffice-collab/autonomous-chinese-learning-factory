import hashlib
import json
from unittest.mock import Mock

import pytest

from acl_factory.autonomous import Store, cycle
from acl_factory.lesson_v2 import course, tone


def test_private_receipt_and_retries(tmp_path, monkeypatch):
    (tmp_path / "lesson").mkdir()
    (tmp_path / "lesson" / "lesson.mp4").write_bytes(b"mp4")
    digest = hashlib.sha256(b"mp4").hexdigest()
    store = Store()
    monkeypatch.setattr("time.sleep", lambda _: None)
    store.request = Mock(
        side_effect=[TimeoutError(), b"{}", json.dumps({"sha256": digest}).encode()]
    )
    store.preview(tmp_path, 2, "test")
    assert store.request.call_count == 3
    store.request.assert_called_with(
        "POST", f"test/02-{digest}.mp4", b"mp4", preview=True
    )
    with pytest.raises(ValueError):
        store.preview(tmp_path, 1, "../daily")
    store.request = Mock(return_value=b"{}")
    with pytest.raises(ValueError, match="receipt"):
        store.preview(tmp_path, 1, "daily")


def test_daily_preview_separate_from_zip():
    store = Mock()
    store.history.return_value = []

    def build(root, n):
        (root / "lesson").mkdir()
        (root / "lesson" / "lesson.mp4").write_bytes(b"film")
        return b"zip"

    assert cycle(store, None, build) == "verified 1"
    assert store.preview.call_args.args[1:] == (1, "daily")
    store.put.assert_called_once_with("01.zip", b"zip")


def test_tone_advice():
    lessons = course()
    assert "first rise" in tone(lessons[0].phrases[0])
    assert "light" in tone(lessons[0].phrases[1])
    assert "rises" in tone(lessons[3].phrases[1])


def test_defects_and_pitch():
    np = pytest.importorskip("numpy")
    from acl_factory.audio_qc import contour_error, inspect_clip

    for value in (0, 32767, 5000):
        with pytest.raises(ValueError):
            inspect_clip(np.full(24000, value, dtype="<i2"))

    def sine(freq, duration):
        return (np.sin(2 * np.pi * freq * np.arange(duration) / 24000) * 4000).astype(
            "<i2"
        )

    x = sine(120, 12000)
    inspect_clip(x)
    assert contour_error(x, sine(120, 16000)) < 0.2
    assert contour_error(x, sine(150, 16000)) > 2


def test_context():
    pytest.importorskip("piper")
    from acl_factory.voice_v2 import direction

    assert direction("Ready?", "question")[-1] > 0
    assert direction("How are you?", "question")[-1] < 0
    assert direction("Slow practice.", "coach")[0] > direction("Practice.", "coach")[0]
