import hashlib
import json
import subprocess
import tempfile
import wave
from pathlib import Path

from . import advert, aura
from .audio_qc import contour_error, inspect_clip, mastering, verify
from .lesson_v2 import CHANNEL, TITLES, lesson_script
from .pathway import lesson_at
from .script_qa import evidence
from .steps import recording
from .studio import RATE

UNIT = RATE // 10
# A name and a small step are new to the mouth, so they are said slowly at once.
SLOW = ("slow", "step", "name")


def key(line):
    return (
        hashlib.sha256((line.speaker + line.style + recording(line)).encode()).hexdigest()
        + ".pcm"
    )


def slower(pace):
    """Every line to repeat is heard twice: at the pace of the level, then this much slower. Beginners get more help."""
    return 0.7 if pace < 1 else 0.82


def repeat_speed(line):
    return getattr(line, "repeat_pace", 0) or line.pace * slower(line.pace)


def aloud(text):
    """Quotation marks are for the eye, the voice gets a colon. And 3.0 is three point zero."""
    return text.replace("3.0", "three point zero").replace(" “", ": ").replace("”", "")


def breathe(data, line, rest=0.4):
    """This word means, a real pause, you. The voice alone runs over the quotation marks."""
    import numpy as np

    from .motion import alignment

    x = np.frombuffer(data, dtype="<i2")
    before = len(line.text.split("“")[0].split())
    rms, edges = alignment(data, line)
    # The quietest moment near the border between the two words, 10 ms a step.
    a, b = max(1, edges[before] - 18), min(len(rms) - 1, edges[before] + 18)
    quiet = np.convolve(rms, np.ones(3) / 3, "same")
    k = a + int(np.argmin(quiet[a:b]))
    left = right = k
    while left > 0 and rms[left - 1] < 0.04 * rms.max():
        left -= 1
    while right < len(rms) - 1 and rms[right + 1] < 0.04 * rms.max():
        right += 1
    more = max(0, round(rest * RATE) - (right - left) * 240)
    cut, fade = k * 240 + 120, np.linspace(1, 0, 96)
    head, tail = x[:cut].astype(float), x[cut:].astype(float)
    head[-96:] *= fade
    tail[:96] *= fade[::-1]
    return np.concatenate([head, np.zeros(more), tail]).astype("<i2").tobytes()


def prepare(root, n, blocks, *, cloud=True):
    from .recovery import current, digest
    from . import google_voice, yunxi
    from .yunxi import path_for, script

    if not cloud:
        raise ValueError("voice profile")
    job = current.get()
    chinese = script(blocks)
    # Written lessons have a pace, their Chinese comes from Google. The others keep the voice they were released with.
    voice = google_voice if any(x.pace for b in blocks for x in b if x.phrase) else yunxi
    missing = {}
    if job:
        job.mark("yunxi")
        for text, (py, marks, *who) in chinese.items():
            cache = "pcm-" + digest(((f"google/{who[0]}/" if who else "yunxi/") + marks + "/" + py).encode())
            saved = job.load(cache)
            if saved is None:
                missing[text] = cache
            else:
                inspect_clip(saved)
                path_for(root, text).write_bytes(saved)

    def persist(text):
        data = path_for(root, text).read_bytes()
        inspect_clip(data)
        job.save(missing[text], data)
        missing.pop(text)
        job.progress(len(chinese) - len(missing), len(chinese))

    if job:
        job.progress(len(chinese) - len(missing), len(chinese))
    speak = voice.prepare_audio(root, blocks, persist) if job else voice.prepare_audio(root, blocks)
    inputs = {}
    for line in [v for block in blocks for v in block]:
        path = root / key(line)
        if path.exists():
            continue
        if line.phrase:
            normal = speak("z", recording(line), False, *([line.pace] if line.pace else []))
            data = normal
            if line.style in SLOW:
                data = speak("z", recording(line), True, *([repeat_speed(line)] if line.pace else []))
                if contour_error(normal, data) > 1:
                    # Use the verified normal take if stretching shifts voiced pitch.
                    data = normal
            path.write_bytes(data)
        else:
            inputs[path.name] = line
    if job:
        job.mark("aura")
    clips = aura.synthesize([(v.speaker, aloud(v.text)) for v in inputs.values()])
    for filename, v in inputs.items():
        clip = clips[v.speaker, aloud(v.text)]
        (root / filename).write_bytes(breathe(clip, v) if "“" in v.text else clip)
    return True


class TimingEstimate(ValueError):
    def __init__(self, i, delta):
        super().__init__(f"timing estimate {i}")
        self.issue = f"section overflow {i} {min(-1, round(delta))}"
        self.section, self.whole = i, False


def fixed(block, u):
    """All Chinese of this chapter comes from earlier lessons. No new text makes it shorter or longer."""
    said = {x.phrase.hanzi for x in block if x.phrase}
    return bool(said) and said <= {p.hanzi for p in u.review}


def revise(job, issue, stuck=False):
    """Ask for a new text. The database allows two attempts, then a person must look.

    stuck: the writer cannot help, so the approved lesson waits instead of being thrown away."""
    if not stuck and (job.state.get("correction") or {}).get("attempt", 0) < 2:
        job.call("timing", issue=issue)
    else:
        job.stage = "timing_hold"


def spoken(line):
    """Seconds of a clip: Yunxi on 120 real phrases, Google on 48, English on 670 recordings of a real voice."""
    if not line.phrase:
        return 0.36 + 0.058 * len(line.text) + (0.3 if "“" in line.text else 0)
    pace = getattr(line, "pace", 0)
    if pace:
        from .punctuation import clauses, shown

        speech = 0.3 + 0.165 * len(line.text) + 0.24 * len(clauses(shown(line.phrase)))
        return speech / (repeat_speed(line) if line.style in SLOW else pace)
    return (0.47 + 0.153 * len(line.text)) / (0.82 if line.style == "slow" else 1)


def least(block, i):
    """The shortest this chapter can be, with the pauses that timing.plan allows."""
    from .timing import limits

    return sum(spoken(x) + limits(x, i, j == len(block) - 1)[0] / 10 for j, x in enumerate(block))


def estimate(blocks, layout=None):
    # Reject impossible schedules before reserving TTS. Exact PCM durations govern fit.
    from .timing import TARGET, MARGIN, TOTAL, TimingError, natural

    if layout:
        try:
            natural([[(x, round(spoken(x) * 10)) for x in block] for block in blocks], layout)
        except TimingError as exc:
            raise TimingEstimate(exc.section, exc.report["delta"]) from exc
        return

    required = []
    for i, block in enumerate(blocks):
        floor = least([x for x in block if not x.optional], i)
        if floor * 10 > TARGET[i] + MARGIN[i]:
            raise TimingEstimate(i, TARGET[i] + MARGIN[i] - floor * 10)
        required.append(max(TARGET[i] - MARGIN[i], floor * 10))
    if sum(required) > TOTAL:
        # No chapter is to blame, so the whole lesson is written again.
        raise TimingEstimate(0, TOTAL - sum(required))


def fit(blocks, n, root, layout=None):
    from .timing import natural, plan

    sections = []
    for block in blocks:
        section = []
        for line in block:
            size = (root / key(line)).stat().st_size
            if not size or size % 2:
                raise ValueError("invalid PCM")
            section.append((line, (size // 2 + UNIT - 1) // UNIT))
        sections.append(section)
    return natural(sections, layout) if layout else plan(sections)


def stamp(t):
    return f"00:{t // 600:02}:{t // 10 % 60:02},{t % 10}00"


def check_captions(expected, actual):
    def records(s):
        return [
            tuple(x.strip() for x in cue.splitlines()[1:])
            for cue in s.replace("\r", "").strip().split("\n\n")
        ]

    if not expected.strip() or records(expected) != records(actual):
        raise ValueError("embedded subtitle drift")


def encode(root, out, n, events, cloud=True, layout=None):
    if not cloud:
        raise ValueError("voice profile")
    from . import motion
    from .punctuation import shown

    titles = layout.titles if layout else TITLES
    last = [end for *_, end, _, line in events if line.style == advert.STYLE][-1:]
    music = (0, 1, 5, 11) if layout else (0, 1, 7, 10, 11)
    subs = []
    details = []

    def subtitle(start, stop, text):
        subs.append(f"{len(subs) + 1}\n{stamp(start)} --> {stamp(stop)}\n{text}\n")

    with wave.open(str(root / "speech.wav"), "wb") as wav:
        wav.setparams((1, 2, RATE, 0, "NONE", ""))
        prior = -1
        reveal = False
        for s, t, end, i, line in events:
            data = (root / key(line)).read_bytes()
            inspect_clip(data)
            if not any(data) or len(data) > (t - s) * UNIT * 2:
                raise ValueError("invalid speech")
            wav.writeframes(motion.score(data, s, t, end, i, (advert.STYLE if line.style == advert.STYLE else i) != prior, reveal, end in (*last, events[-1][2]), music))
            prior = advert.STYLE if line.style == advert.STYLE else i
            reveal = end - t >= 40
            practice = end - t >= 40
            caption = (
                "Listen closely"
                if line.hidden
                else f"{shown(line.phrase)}   {line.phrase.pinyin}\n{line.phrase.gloss}"
                if line.phrase
                else line.text
            )
            subtitle(s, t, caption)
            if practice:
                subtitle(t, end, "Your turn")
            details.append(
                {
                    "section": advert.SECTION if line.style == advert.STYLE else titles[i],
                    "start": s / 10,
                    "speech_end": t / 10,
                    "pause": (end - t) / 10,
                    "direction": line.style,
                    "spoken": line.text,
                    "speaker": "zm_yunxi" if line.phrase else line.speaker,
                    "hidden": line.hidden,
                }
            )
    (out / "lesson.srt").write_text("\n".join(subs), encoding="utf8")
    (out / "script.json").write_text(json.dumps(details, ensure_ascii=False, indent=2))
    motion.render(root, out, n, events, key, cloud, mastering(root / "speech.wav"))
    embedded = subprocess.check_output(
        [
            "ffmpeg",
            "-v",
            "error",
            "-i",
            str(out / "lesson.mp4"),
            "-map",
            "0:s:0",
            "-f",
            "srt",
            "pipe:1",
        ],
        timeout=30,
    ).decode("utf8")
    check_captions((out / "lesson.srt").read_text(), embedded)
    streams = json.loads(
        subprocess.check_output(
            [
                "ffprobe",
                "-v",
                "error",
                "-show_streams",
                "-of",
                "json",
                str(out / "lesson.mp4"),
            ],
            timeout=30,
        )
    )["streams"]
    expected = json.loads((out / "motion.json").read_text())["resolution"]
    if [
        [x.get("width"), x.get("height")] for x in streams if x["codec_type"] == "video"
    ] != [expected]:
        raise ValueError("resolution mismatch")
    if sorted(x["codec_name"] for x in streams) != ["aac", "h264", "mov_text"] or any(
        abs(float(x["duration"]) - events[-1][2] / 10) > 0.05
        for x in streams
        if x["codec_type"] != "subtitle"
    ):
        raise ValueError("invalid media")


def render_directed(out, n, copy, source, trace, *, paired=True, book=True):
    from . import order
    from .timing import TOTAL

    lesson = lesson_at(n)
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        blocks = lesson_script(n, copy, paired=paired)
        layout = order.of(copy.plan)
        from .art import register
        from .recovery import current

        try:
            estimate(blocks, layout)
        except TimingEstimate as exc:
            job = current.get()
            if job:
                job.mark("timing")
                revise(job, exc.issue, fixed(blocks[exc.section], copy))
            raise
        register(copy)
        ad = [advert.LINES] if book and advert.belongs(n, copy.plan) else []
        cloud = prepare(root, n, [*blocks, *ad])
        if not cloud:
            raise ValueError("unapproved voices")
        if current.get():
            current.get().mark("timing")
        try:
            events = fit(blocks, n, root, layout)
        except ValueError as exc:
            job = current.get()
            from .timing import TimingError

            if job and isinstance(exc, TimingError) and job.state.get("timing18"):
                job.call("timing18", value=exc.report)
            if job and str(exc).startswith(("section overflow ", "section underfill ")):
                # The same text and speech would fail the same way on every run.
                stuck = isinstance(exc, TimingError) and not exc.whole and fixed(blocks[exc.section], copy)
                revise(job, str(exc), stuck)
            raise
        report = evidence(n, events, copy, paired=paired)
        if current.get():
            if current.get().state.get("timing18"):
                current.get().call("timing18", value=report["timing"])
            current.get().mark("render")
        if ad:  # after every report about the lesson itself
            sizes = [((root / key(x)).stat().st_size // 2 + UNIT - 1) // UNIT for x in advert.LINES]
            events = advert.place(events, sizes)
        out.mkdir()
        (out / "teaching.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=2)
        )
        encode(root, out, n, events, cloud, layout)
        if current.get():
            current.get().mark("media_check")
        verify(out, root, events, key, stamp, events[-1][2])
    turns = sum(e - t >= 40 for s, t, e, i, l in events)
    if turns < 20 or not layout and events[-1][2] != TOTAL:
        raise ValueError("lesson acceptance")
    info = {
        "lesson": lesson.lesson_id,
        "title": f"{CHANNEL} | Lesson {n} | {report['topic']}",
        "description": f"Practice {report['topic']} with {turns} speaking turns.",
        "voice": "directed",
        "speakers": ["orpheus", "luna", "zm_yunxi"],
        "status": "needs_approval",
        "sha256": hashlib.sha256((out / "lesson.mp4").read_bytes()).hexdigest(),
    }
    (out / "review.json").write_text(json.dumps(info, indent=2))
    return source
