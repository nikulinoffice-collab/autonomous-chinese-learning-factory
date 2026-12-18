import hashlib
import itertools
import json

import pytest

from acl_factory import delivery, studio


def test_all_lessons():
    for lesson in studio.course():
        rows = studio.script(lesson.number)
        assert len(rows) == 40
        phrases = {x[2] for x in rows}
        assert set(lesson.phrases) <= phrases
        for n in lesson.review:
            assert set(studio.course()[n - 1].phrases) <= phrases
        steps = list(studio.timeline(rows, lambda *_: b"aa"))
        assert steps[0][0] == 0 and steps[-1][1] == 6000
        assert all(a[1] == b[0] for a, b in itertools.pairwise(steps))
        pauses = [x for x in steps if not x[-1]]
        assert len(pauses) == 40
        assert all(t - s == 50 and (i < 3 or p is None) for s, t, i, _, p, _ in pauses)


def test_overflow():
    with pytest.raises(ValueError):
        list(studio.timeline(studio.script(1), lambda *_: b"a" * 500000))


def test_restart(tmp_path, monkeypatch):
    def fail(*args):
        raise RuntimeError

    monkeypatch.setattr(delivery, "render", fail)
    with pytest.raises(RuntimeError):
        delivery.daily(tmp_path, "2026-01-01", "draft")
    monkeypatch.setattr(delivery, "render", lambda path, *_: path.mkdir())
    for i in range(1, 8):
        day = f"2026-01-{i:02}"
        assert delivery.daily(tmp_path, day, "draft").endswith(f"-0{i}")
        assert delivery.daily(tmp_path, day, "draft") == "already rendered"
    (tmp_path / "PAUSE").touch()
    assert delivery.daily(tmp_path, "2026-01-08", "draft") == "paused"


def test_publication_guards(tmp_path):
    for name in ("lesson.srt", "lesson.mp4", "cover.png"):
        (tmp_path / name).write_bytes(b"test")
    meta = {
        "lesson": tmp_path.name,
        "status": "needs_approval",
        "voice": "draft",
        "sha256": hashlib.sha256(b"test").hexdigest(),
    }
    file = tmp_path / "review.json"
    file.write_text(json.dumps(meta))
    with pytest.raises(ValueError):
        delivery.upload(tmp_path, delivery.fingerprint(tmp_path))
    file.write_text(json.dumps(dict(meta, voice="kokoro")))
    digest = delivery.fingerprint(tmp_path)
    (tmp_path / "lesson.srt").write_text("edited")
    with pytest.raises(ValueError):
        delivery.upload(tmp_path, digest)
    (tmp_path / "upload.json").touch()
    with pytest.raises(ValueError):
        delivery.upload(tmp_path, delivery.fingerprint(tmp_path))
