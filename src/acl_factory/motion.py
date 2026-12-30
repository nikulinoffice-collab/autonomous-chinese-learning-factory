"""Variable-frame-rate motion and score. 25 fps time base, held frames for reading."""

import bisect
import json
import math
import os
import subprocess
import time
from fractions import Fraction
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from . import advert, art
from .punctuation import beside
from .studio import RATE

FPS = 25
INK_REST = 25  # a finished character stays for one second


def score(data, s, t, end, i, first, answer, closing=False, music=(0, 1, 7, 10, 11)):
    # Original plucked pentatonic motif, quietly restated at chapter boundaries.
    x = np.zeros((end - s) * (RATE // 10), dtype=float)
    y = np.frombuffer(data, dtype="<i2") / 32768
    x[: len(y)] = y

    def pluck(offset, note, level, decay):
        j = round(offset * RATE)
        length = min(int(RATE * decay * 5), len(x) - j)
        if length <= 0:
            return
        a = np.arange(length) / RATE
        angle = 2 * math.pi * 440 * (2 ** ((note - 69) / 12)) * a
        chime = (
            np.sin(angle) + 0.28 * np.sin(angle * 2.002) + 0.10 * np.sin(angle * 3.01)
        ) * np.exp(-a / decay)
        gate = np.minimum(1, np.minimum(a, a[-1] - a) * 90)
        duck = np.where(j + np.arange(length) < len(y), 0.27, 1.0)
        x[j : j + length] += level * duck * gate * chime

    if not s:
        for j, note in enumerate([62, 66, 69, 71, 76]):
            pluck(0.22 * j, note, 0.064, 0.32)
    elif first:
        pluck(0.0, 76, 0.045, 0.11)
        pluck(0.14, 81, 0.036, 0.13)
    elif answer:
        pluck(0, 78, 0.037, 0.12)
        pluck(0.12, 81, 0.04, 0.12)
    elif end - t >= 40:
        pluck(len(x) / RATE - 0.24, 81, 0.027, 0.065)
    if i in music and end - t < 40:
        scale = [50, 57, 59, 64, 62, 69, 66, 57]
        for j in range((s + 7) // 8, (end + 7) // 8):
            pluck((8 * j - s) / 10, scale[j % 8], 0.011, 0.44)
    if closing:
        for j, note in enumerate([71, 69, 66, 62]):
            pluck(len(x) / RATE - 1.6 + j * 0.29, note, 0.046, 0.29)
    return (np.clip(x, -0.95, 0.95) * 32767).astype("<i2").tobytes()


def alignment(data, line):
    """Where each English word or Chinese character begins, in hundredths of a second."""
    rms = np.sqrt(
        (
            np.frombuffer(data, dtype="<i2")[: len(data) // 480 * 240]
            .reshape(-1, 240)
            .astype(float)
            ** 2
        ).mean(axis=1)
    )
    if line.phrase:
        return rms, syllables(rms, line)
    weights = [
        max(2, len(w.strip(".,?!")) ** 0.78) + (1 if w[-1] in ",!?. " else 0)
        for w in line.text.split()
    ]
    cumulative = np.cumsum(weights)
    edges = [0]
    for j in cumulative[:-1]:
        k = int(j / cumulative[-1] * len(rms))
        a = max(edges[-1] + 1, k - 9)
        b = min(len(rms), k + 10)
        if a < b:
            k = a + int(
                np.argmin(
                    rms[a:b] / max(1, rms.max()) + 0.018 * abs(np.arange(a, b) - k)
                )
            )
        edges.append(k)
    edges.append(len(rms))
    return rms, edges


def syllables(rms, line):
    """Measured on 120 real phrases of Yunxi against the durations inside the voice model.

    The clip ends in silence, the first syllable is longer, the last one shorter, and a comma
    makes the syllable before it longer. A quiet moment is mostly the start of a consonant,
    not a border, so none is searched for. Mean error 34 ms, before it was 72.
    """
    count = len(line.text)
    weights = np.ones(count)
    if count > 1:
        weights[0] += 0.4
        weights[-1] -= 0.2
        for i, mark in enumerate(beside(line.phrase)[: count - 1]):
            weights[i] += 0.5 if mark else 0
    voice = np.flatnonzero(rms >= 0.02 * rms.max())
    start, stop = int(voice[0]), int(voice[-1]) + 1
    inner = start + np.cumsum(weights)[:-1] / weights.sum() * (stop - start)
    return [0, *(int(k) for k in inner), len(rms)]


def transition(previous, current, idx, steps, kind):
    p = 1 - (1 - idx / steps) ** 3
    if kind == 0:
        return Image.blend(previous, current, p)
    if kind == 1:
        x = round(1280 * p)
        im = previous.copy()
        im.paste(current.crop((0, 0, x, 720)), (0, 0))
        ImageDraw.Draw(im).rectangle((x - 8, 0, x, 720), art.GOLD)
        return im
    im = previous.copy()
    w = int(690 * p)
    im.paste(
        current.crop((49, 103, 739, 645)).resize((max(1, w), 542)), (394 - w // 2, 103)
    )
    return im


def shots(root, n, events, key, cloud, lean):
    last_tick = events[-1][2] * FPS // 10 - 1
    spans={}
    for s,_,end,i,_ in (e for e in events if e[4].style != advert.STYLE):
        spans.setdefault(i,[s,0])[1]=end
    previous = None
    chapter = -1
    intro = 135
    cover = art.poster(n)
    for k in range(14):
        p = 1 - (1 - k / 14) ** 3
        im = art.poster(n, p)
        dx = int((1 - p) * 42)
        im = im.crop((dx, dx // 2, 1280 - dx, 720 - dx // 2)).resize((1280, 720))
        yield k, Image.blend(Image.new("RGB", im.size, art.INK), im, min(1, k / 6))
    yield 14, cover
    previous = cover
    for num, (s, t, end, i, line) in enumerate(events):
        if line.style == advert.STYLE:
            if events[num - 1][4].style != advert.STYLE:
                rows = [e for e in events if e[4].style == advert.STYLE]
                clips = [(root / key(e[4])).read_bytes() for e in rows]
                for k, im in advert.shots(rows, clips, FPS, 2 if lean else 1):
                    if k < rows[0][0] * FPS // 10 + 8:
                        im = transition(previous, im, k - rows[0][0] * FPS // 10 + 1, 9, 1)
                    else:
                        previous = im
                    yield k, im
            continue
        start, stop, finish = (round(j * FPS / 10) for j in (s, t, end))
        if finish <= intro:
            continue
        show = max(start, intro)
        practice = end - t >= 40
        # Stroke order is drawn for single words, not for a whole sentence.
        # It is shown whole first and drawn at the second hearing, while the learner repeats it.
        ink = i in (art.LAYOUT.words if art.LAYOUT else (3,)) and line.phrase is not None and practice
        drawn = max(show + 1, finish - INK_REST)
        data = (root / key(line)).read_bytes()
        rms, edges = alignment(data, line)
        keys = {show, stop}
        if ink:
            keys.update(range(show, drawn, 3 if lean else 2))
            keys.update((drawn, finish - 1))
        else:
            keys.update(
                range(
                    show,
                    stop,
                    (6 if lean else 4) if not line.phrase else (5 if lean else 3),
                )
            )
        keys.update(start + round(v / 4) for v in edges[:-1])
        if practice:
            keys.update(range(stop, finish, 12 if lean else 6))
            keys.update(range(finish - 25, stop, -25))
        if finish - stop > 22:
            keys.update((stop + 9, stop + 12))
        first = i != chapter
        complete = False
        steps = (5 if lean else 8) if first else 0
        if not first and num and events[num - 1][2] - events[num - 1][1] >= 40:
            steps = 3
        next_tick = show
        for k in sorted(x for x in keys if show <= x < finish):
            if k < next_tick:
                continue
            if k >= last_tick - 104:
                break
            elapsed = max(0, (k - start) * 4)
            turn = practice and k >= stop
            active = bisect.bisect_right(edges, elapsed) - 1
            if active >= len(edges) - 1 or k >= stop:
                active = -1
            phase = (
                1
                if active < 0
                else max(
                    0.03,
                    min(
                        1,
                        (elapsed - edges[active] + 4)
                        / max(1, edges[active + 1] - edges[active]),
                    ),
                )
            )
            energy = rms[elapsed : elapsed + 9]
            mouth = (
                0
                if turn or not len(energy)
                else int(np.clip(round(energy.mean() / 1250), 0, 3))
            )
            begin,finish_tick=spans[i]
            frac = max(0,min(1,(10*k/FPS-begin)/(finish_tick-begin)))
            stroke = (
                min(1, (k - show) / (drawn - show))
                if ink
                else None
            )
            if ink and stroke == 1:
                complete = True
            im = art.frame(
                n,
                i,
                line,
                frac,
                turn,
                (finish - k) / FPS,
                (finish - k) / (finish - stop),
                active,
                mouth,
                k - stop in (9, 10, 11),
                stroke,
                phase,
                cloud,
            )
            if steps and k == show and previous is not None:
                steps = min(steps, finish - k - 1)
                for j in range(steps):
                    yield (
                        k + j,
                        transition(
                            previous, im, j + 1, steps + 1, i % 2 if first else 2
                        ),
                    )
                if k + steps < finish:
                    yield k + steps, im
                next_tick = k + steps + 1
                steps = 0
            else:
                yield k, im
            previous = im
        if ink and not complete:
            raise ValueError("incomplete handwriting")
        chapter = i
    closing = art.poster(n, end=True)
    for j in range(8):
        yield last_tick - 104 + j, transition(previous, closing, j + 1, 8, 1)
    yield last_tick, closing


def mux_audio(cmd):
    for retry in range(2):
        try:
            subprocess.run(cmd, check=True, timeout=300)
            return retry
        except subprocess.SubprocessError:
            if retry:
                raise


def render(root, out, n, events, key, cloud, filter_audio):
    import shutil

    import av

    cloud_host = bool(os.getenv("RENDER")) or os.getenv("MM_COMPACT") == "1"
    art.poster(n).save(out / "cover.png")
    part = root / "silent.mp4"
    video = out / "lesson.mp4"
    if shutil.disk_usage(root).free < 64 * 1024**2:
        raise OSError("insufficient space for render")
    since = time.monotonic()
    mux_retries = 0
    for attempt in range(2):
        lean = cloud_host
        width, height = (1280, 720) if lean else (1920, 1080)
        # Retry with stronger compression at the same canvas size.
        last = -1
        count = 0
        with av.open(str(part), "w") as mux:
            stream = mux.add_stream("libx264", rate=FPS)
            stream.width = width
            stream.height = height
            stream.pix_fmt = "yuv420p"
            stream.codec_context.time_base = Fraction(1, FPS)
            stream.codec_context.thread_count = 2
            stream.options = {
                "preset": "veryfast",
                "crf": str((28 if lean else 26) + attempt * 4),
                "bf": "0",
                "g": "450",
                "sc_threshold": "0",
                "tune": "stillimage",
                "rc-lookahead": "4",
            }
            for tick, im in shots(root, n, events, key, cloud, lean):
                if tick <= last:
                    raise ValueError("nonmonotone frames")
                f = av.VideoFrame.from_image(im).reformat(
                    width=width, height=height, format="yuv420p"
                )
                f.pts = last = tick
                for packet in stream.encode(f):
                    mux.mux(packet)
                count += 1
            for packet in stream.encode():
                mux.mux(packet)
        if last != events[-1][2] * FPS // 10 - 1 or count < 800:
            raise ValueError("timeline")
        mux_retries += mux_audio(
            [
                "ffmpeg",
                "-v",
                "error",
                "-y",
                "-i",
                str(part),
                "-i",
                str(root / "speech.wav"),
                "-i",
                str(out / "lesson.srt"),
                "-map",
                "0:v",
                "-map",
                "1:a",
                "-map",
                "2:s",
                "-c:s",
                "mov_text",
                "-metadata:s:s:0",
                "language=eng",
                "-c:v",
                "copy",
                "-af",
                filter_audio,
                "-ar",
                str(RATE),
                "-c:a",
                "aac",
                "-b:a",
                "64k",
                "-movflags",
                "+faststart",
                str(video),
            ],
        )
        if video.stat().st_size <= 15_400_000:
            break
    else:
        raise ValueError("video budget")
    stats = {
        "size": video.stat().st_size,
        "frames": count,
        "handwriting_checked": True,
        "resolution": [width, height],
        "seconds": round(time.monotonic() - since, 1),
        "timebase_fps": FPS,
        "profile": "compact" if lean else "full",
        "retry": attempt,
        "mux_retries": mux_retries,
        "voices": "Orpheus + Luna + Yunxi" if cloud else "Joe + Yunxi",
    }
    print("motion verified", json.dumps(stats), flush=True)
    (out / "motion.json").write_text(json.dumps(stats, indent=2))
    shutil.copyfile(Path(__file__).with_name("ARPHICPL.TXT"), out / "ARPHICPL.TXT")
