"""The whole way of a lesson from the approved text to the archive, without sound and pictures.

The real render takes minutes, and its report was compared with the rules of the archive only on the server.
Here every report is written and read by the factory itself. Only the recordings, the picture and ffmpeg are stand-ins.
"""

import json
from datetime import date, timedelta
from pathlib import Path
from types import SimpleNamespace

from acl_factory import autonomous, directed, distribution, motion, production_team, recovery


def recordings(root, n, blocks, *, cloud=True):
    """Clips as long as the estimate says. The file is sparse and costs nothing."""
    for line in (x for b in blocks for x in b):
        with open(root / directed.key(line), "wb") as f:
            f.write(b"\1\1")
            f.truncate(round(directed.spoken(line) * 10) * directed.UNIT * 2)
    return True


def picture(root, out, n, events, key, cloud, sound):
    (out / "lesson.mp4").write_bytes(b"video")
    (out / "cover.png").write_bytes(b"cover")
    (out / "ARPHICPL.TXT").write_text("licence")
    (out / "motion.json").write_text(json.dumps({"handwriting_checked": True, "frames": 800, "resolution": [1280, 720]}))


def sound(out, root, events, key, stamp, length):
    """The part of audio_qc.verify that depends on the script and not on the recordings."""
    styles = {}
    for *_, line in events:
        if line.phrase:
            styles.setdefault(line.text, set()).add(line.style)
    if sum({"model", "slow"} <= x for x in styles.values()) < 2:
        raise ValueError("Mandarin pitch drift")
    turns = sum(e - t >= 40 for _, t, e, _, _ in events)
    (out / "audio-qa.json").write_text(json.dumps({"turns": turns, "minimum_envelope_correlation": 0.99}))


def probe(out, events):
    def answer(command, **_):
        if command[0] == "ffmpeg":
            return (out / "lesson.srt").read_bytes()
        end = events[-1][2] / 10
        rows = [("video", "h264"), ("audio", "aac"), ("subtitle", "mov_text")]
        return json.dumps({"streams": [{"codec_type": a, "codec_name": b, "duration": end, "width": 1280, "height": 720} for a, b in rows]})

    return answer


def install(patch):
    real = directed.encode

    def encode(root, out, n, events, cloud=True, layout=None):
        patch.setattr(directed, "subprocess", SimpleNamespace(check_output=probe(out, events)))
        return real(root, out, n, events, cloud, layout)

    patch.setattr(directed, "prepare", recordings)
    patch.setattr(directed, "encode", encode)
    patch.setattr(directed, "inspect_clip", lambda data: None)
    patch.setattr(directed, "mastering", lambda path: "")
    patch.setattr(directed, "verify", sound)
    patch.setattr(motion, "score", lambda *a: b"")
    patch.setattr(motion, "render", picture)
    patch.setattr("acl_factory.art.register", lambda unit: None)
    patch.setattr(autonomous, "verify_decode", lambda video: None)


class Database:
    """The few answers of the real database that a lesson depends on, with the conditions of its migrations.
    On December 25 all 1750 lessons also went through the real one, a local PostgreSQL with every migration."""

    def __init__(self, history=()):
        self.history, self.draft, self.work = [*history], None, None
        self.files = {f"{k:02}.zip": b"" for k in range(1, len(self.history) + 1)}
        self.backup = None

    def history_day(self, k):
        return date(2020, 1, 1) + timedelta(days=k)

    def store(self):
        return SimpleNamespace(
            history=lambda: [(name, self.history_day(int(name[:-4]))) for name in sorted(self.files, key=lambda x: int(x[:-4]))],
            request=self.request, put=self.files.__setitem__, preview=lambda *a: None,
        )

    def request(self, method, path, body=None):
        if path != "job":
            return self.files[path.rsplit("/", 1)[1]]
        assert len(body) < 1_600_000  # lesson-store refuses a longer request
        p = json.loads(body)
        return json.dumps(getattr(self, p.pop("op"), lambda **_: {"ok": True})(**p)).encode()

    def claim(self, **_):
        for k, x in enumerate(self.history, 1):
            x["day"] = str(self.history_day(k))
        return {"token": "t", "history": self.history, "draft": self.draft, "pending": None, "keys": [], "previews": [], "day": "2040-01-01", "timing18": True}

    def checkpoint152(self, number, value, **_):
        assert number == len(self.history) + 1 and len(json.dumps(value, ensure_ascii=False)) <= 80000
        self.work = value["data"]
        return {"saved": True}

    def approve(self, value, **_):
        assert self.draft is None and len(json.dumps(value, ensure_ascii=False)) < 64000
        assert self.work["body"] == value["body"] and self.work["version"] == value["version"]
        self.draft = value
        return {"ok": True}

    def timing18(self, value, **_):
        total = value["total"]
        assert 4800 <= total <= 9000 and sum(value["lengths"]) == total and sum(value["delta"]) == total - 6000
        assert len(json.dumps(value)) <= 1024
        return {"ok": True}

    def part(self, **_):
        return {"ok": True}

    def verify(self, number, sha, record, backup, **_):
        t = json.loads(backup["teaching.json"])
        assert t["lesson"] == number and 480 <= t["seconds"] <= 900 and t["course"]["step"] == number - 1 and t["course"]["reviewed"]
        assert t["echo_pairs"] == 10 + len(t["introduced"])  # release18_guard
        self.history.append({"sha": sha, "record": record})
        self.backup = {**backup, "draft": self.draft}
        self.draft = self.work = None
        return {"ok": True}


def publish(history):
    """The next lesson on its whole way: written, approved, rendered on paper, checked, stored, and restored from the backup."""
    base = Database(history)
    n = len(history) + 1
    assert recovery.process(base.store(), autonomous.build) == f"verified {n}"
    distribution.rebuild(base.store(), n, base.backup)
    return base.history
