"""Private, bounded sample of six locked scripts. No publication or lesson state."""
import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path
from types import SimpleNamespace

from . import agents, art, audio_qc, aura, directed, google_voice, lesson_audit, motion
from . import order, punctuation, script_qa, timing
from .curriculum import Phrase
from .lesson_v2 import Line
from .quota import Denied
from .studio import RATE

# Lesson and zero-based utterance in the two scenes of the locked edition.
SELECTION = ((1, 0), (106, 1), (187, 3), (330, 6), (624, 0), (1314, 0))


def phrase(raw, gloss):
    z = punctuation.bare(raw)
    marks = punctuation.authored(raw) or ""
    py = punctuation.voiced(punctuation.marked(z, gloss, marks), agents.reading(z))
    return Phrase(z, py, gloss, marks)


def plan():
    rows = lesson_audit.catalogue()
    out = []
    for level, (n, index) in enumerate(SELECTION, 1):
        row = rows[n - 1]
        if row["number"] != n or not lesson_audit.review(row)["approved"]:
            raise ValueError("unverified lesson")
        story = "questions" in row
        scene = [phrase(*pair) for pair in row["talks"][index // 4]]
        p = scene[index % 4]
        woman = not story and p in order.hers(scene)
        layout = order.STORY if story else order.TALKS
        pace, slow, rest = order.training(level, n)
        lines = [Line(p.gloss, "story", speaker="luna")]
        for echo, style in enumerate(("model", "slow"), 1):
            lines.append(Line(p.hanzi, style, phrase=p, pace=pace, repeat_pace=slow,
                              echo=echo, gap=.8 if echo == 1 else 4.5, woman=woman,
                              speaker="luna" if woman else "orpheus",
                              extra_rest=rest if len(p.hanzi) >= 8 else 0))
        xml = google_voice.ssml(p.pinyin, p.hanzi, punctuation.shown(p))
        out.append((row, layout, layout.repeat[index // 4], lines, xml))
    return out


def budget(samples):
    return {"google": sum(len(x[-1]) for x in samples),
            "aura": sum(len(x[3][0].text) for x in samples), "requests_max": 2 * len(samples)}


def check_preview_services():
    if not all(os.getenv(k) for k in ("STORAGE_HOST", "STORAGE_WORKER_TOKEN")):
        raise Denied("remote ledger required")
    google_voice.credentials()
    aura.credentials()
    assets = Path(os.getenv("MANDARIN_ASSETS", "/opt/mandarin"))
    if not all((assets / f).is_file() for f in ("hear.onnx", "hear.txt")):
        raise Denied("recognizer missing")


def record(root, samples):
    from .recovery import current
    if current.get() is not None or os.getenv("PREVIEW_FREE_CONFIRMED") != "true":
        raise Denied("private preview disabled")
    check_preview_services()
    cost = budget(samples)
    if cost["google"] > google_voice.BATCH or cost["aura"] > 500 or cost["requests_max"] > 12:
        raise Denied("preview limit")
    batch, expected = [], {}
    for row, _, _, lines, xml in samples:
        key = str(row["number"])
        batch.append((key, xml, google_voice.VOICES[lines[1].woman][0]))
        expected[key] = [lines[1].phrase.pinyin]
    clips = google_voice.record(batch)
    audio = {}
    for row, _, _, lines, _ in samples:
        key = str(row["number"])
        normal, slow = [google_voice.stretch(clips[key], rate) if rate != 1 else clips[key]
                        for rate in (lines[1].pace, lines[2].repeat_pace)]
        audio_qc.inspect_clip(normal)
        audio_qc.inspect_clip(slow)
        if len(slow) <= len(normal) or audio_qc.contour_error(normal, slow) > 1:
            raise ValueError("unstable pitch or speed")
        audio[key] = normal
        audio[key + "-slow"] = slow
        expected[key + "-slow"] = expected[key]
    if google_voice.check(root, audio, expected):
        raise ValueError("recognition mismatch")
    english = aura.synthesize([("luna", lines[0].text) for _, _, _, lines, _ in samples])
    return [[english["luna", lines[0].text], audio[str(row["number"])], audio[str(row["number"])+"-slow"]]
            for row, _, _, lines, _ in samples]


def frames(samples, recordings, pcm):
    # The worker lock isolates the same global drawing state used by normal lessons.
    for (row, layout, chapter, lines, _), clips in zip(samples, recordings, strict=True):
        art.LAYOUT, art.CURRENT_TITLE = layout, row["title"]
        art.CURRENT_THEME = art.theme_for(SimpleNamespace(scene=row["title"], words=[
            SimpleNamespace(gloss=t) for t in (row.get("words") or row.get("new") or {}).values()]))
        art.base.cache_clear()
        section = [(line, (len(data)+RATE//5-1)//(RATE//5)) for line, data in zip(lines, clips, strict=True)]
        for j, (line, ticks) in enumerate(section):
            gap = timing.pause(section, j, False, False, j == 2)
            rms, edges = motion.alignment(clips[j], line)
            pcm.write(clips[j])
            pcm.write(bytes((ticks+gap)*(RATE//5)-len(clips[j])))
            for k in range(ticks+gap):
                elapsed = 10*k
                active = next((i for i, stop in enumerate(edges[1:]) if elapsed < stop), -1)
                mouth = min(3, int(rms[elapsed]/1250)) if elapsed < len(rms) else 0
                yield art.frame(row["number"], chapter, line, (j+k/(ticks+gap))/3,
                                j == 2 and k >= ticks, (ticks+gap-k)/10, (ticks+gap-k)/gap,
                                active, mouth, k in (ticks+2, ticks+3), None, 1, True)


def encode(root, samples, recordings):
    video, raw, output = root/"video.mp4", root/"sound.pcm", root/"preview.mp4"
    with raw.open("wb") as pcm, subprocess.Popen([
        "ffmpeg", "-v", "error", "-f", "rawvideo", "-s", "1280x720", "-pix_fmt", "rgb24",
        "-r", "10", "-i", "-", "-an", "-c:v", "libx264", "-threads", "1",
        "-preset", "veryfast", "-crf", "19", "-pix_fmt", "yuv420p", str(video)
    ], stdin=subprocess.PIPE) as proc:
        try:
            for image in frames(samples, recordings, pcm):
                proc.stdin.write(image.tobytes())
            proc.stdin.close()
            if proc.wait(timeout=45):
                raise ValueError("preview video")
        finally:
            if proc.poll() is None:
                proc.kill()
    subprocess.run(["ffmpeg", "-v", "error", "-i", str(video), "-f", "s16le", "-ar", str(RATE),
                    "-ac", "1", "-i", str(raw), "-c:v", "copy", "-c:a", "aac",
                    "-movflags", "+faststart", str(output)], check=True, timeout=60)
    info = subprocess.check_output(["ffprobe", "-v", "error", "-show_entries",
        "stream=codec_name,duration", "-of", "json", str(output)], timeout=15)
    streams = {s["codec_name"]: float(s["duration"]) for s in json.loads(info)["streams"]}
    if set(streams) != {"h264", "aac"} or abs(streams["h264"]-streams["aac"]) > .1:
        raise ValueError("preview streams")
    return output.read_bytes()


class PrivateFirst:
    """Keep written approval in memory, never claim a daily job."""
    def __init__(self):
        self.n, self.history, self.state = 1, [], {"draft": None}

    def call(self, op, **kw):
        if op not in ("checkpoint152", "approve"):
            raise ValueError("unexpected private operation")
        self.state[op] = kw["value"]
        return {"saved": True}

    def mark(self, stage):
        raise ValueError("private script refused")


def first_budget(unit):
    """Calculate the complete unique speech request budget, including the advert."""
    from . import advert, yunxi

    blocks = directed.lesson_script(1, unit, paired=True)
    if advert.belongs(1, unit.plan):
        blocks = [*blocks, advert.LINES]
    zh = yunxi.script(blocks)
    en = {(line.speaker, directed.aloud(line.text))
          for block in blocks for line in block if not line.phrase}
    units = sum(len(google_voice.ssml(py, key.split("/")[0], text))
                for key, (py, text, woman) in zh.items())
    return {"google": units, "aura": sum(len(t) for _, t in en),
            "google_requests": len(zh), "aura_requests": len(en)}


def first_plan():
    from . import memory, written
    if not written.protected(1):
        raise ValueError("locked edition required")
    approved = memory.approved(PrivateFirst())
    cost = first_budget(approved[0])
    # Fixed conservative ceilings, not a stale exact count tied to previous narration.
    # The actual provider ledger still reserves every request, including retries.
    if not (0 < cost["google"] <= google_voice.BATCH
            and 0 < cost["aura"] <= min(2500, aura.LIMIT)
            and 0 < cost["google_requests"] <= 45
            and 0 < cost["aura_requests"] <= 75):
        raise ValueError("first lesson budget exceeded")
    return approved


def first_video(root):
    from .autonomous import Store, verify_decode
    from .recovery import current
    if current.get() is not None or not all(os.getenv(k) == "true" for k in (
            "ALLOW_DIAGNOSTICS", "PREVIEW_FREE_CONFIRMED", "PREVIEW_FULL_FIRST")):
        raise Denied("private lesson disabled")
    check_preview_services()
    out = root / "lesson"
    directed.render_directed(out, 1, *first_plan())
    path = out / "lesson.mp4"
    verify_decode(path)
    if path.stat().st_size > 16_000_000:
        raise ValueError("private video size")
    Store().preview(root, 1, "test")
    return path.read_bytes()


def render():
    script_qa.preflight()
    if not all(shutil.which(x) for x in ("ffmpeg", "ffprobe")):
        raise ValueError("media tools missing")
    samples = plan()
    art.font(24)
    with tempfile.TemporaryDirectory() as name:
        root = Path(name)
        if os.getenv("PREVIEW_FULL_FIRST") == "true":
            return first_video(root)
        return encode(root, samples, record(root, samples))


_attempted = False
_result = None


def once():
    """Called under the worker lock. A lost HTTP response must not spend quota twice."""
    global _attempted, _result
    if _result is not None:
        return _result
    if _attempted:
        raise ValueError("preview attempt already used")
    _attempted = True
    _result = isolated()
    return _result


def isolated():
    """Limit total wall time. Keep provider diagnostics out of the media stream."""
    import sys
    with tempfile.TemporaryDirectory() as name:
        target = Path(name) / "preview.mp4"
        subprocess.run([sys.executable, "-m", "acl_factory.course_preview", "--render", str(target)],
                       check=True, timeout=1800 if os.getenv("PREVIEW_FULL_FIRST") == "true" else 480,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return target.read_bytes()


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--render", type=Path)
    target = parser.parse_args().render
    if target is None:
        print(json.dumps(budget(plan())))
    else:
        with target.open("xb") as file:
            file.write(render())
