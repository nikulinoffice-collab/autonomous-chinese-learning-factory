"""Measure the actual AAC track and compare speech with its timed source."""

import json
import re
import subprocess

from .studio import RATE

TARGET = -19.0


def measure(path, decoded=None):
    cmd = [
        "ffmpeg",
        "-nostdin",
        "-hide_banner",
        "-nostats",
        "-xerror",
        "-i",
        str(path),
        "-vn",
        "-af",
        "ebur128=peak=true:framelog=verbose",
    ]
    cmd += (
        ["-f", "null", "-"]
        if decoded is None
        else ["-ac", "1", "-ar", str(RATE), "-f", "s16le", "-y", str(decoded)]
    )
    summary = (
        subprocess.run(cmd, capture_output=True, check=True, timeout=240)
        .stderr.decode(errors="replace")
        .split("Summary:")[-1]
    )
    result = {}
    for name, key in [
        ("integrated_lufs", "I"),
        ("true_peak_dbtp", "Peak"),
        ("range_lu", "LRA"),
    ]:
        found = re.search(r"\b" + key + r":\s*(-?\d+(?:\.\d+)?)", summary)
        if not found:
            raise ValueError("unmeasurable audio")
        result[name] = float(found[1])
    return result


def mastering(wav):
    gain = TARGET - measure(wav)["integrated_lufs"]
    if abs(gain) > 12:
        raise ValueError("abnormal master gain")
    return f"volume={gain:.2f}dB,alimiter=limit=0.68:attack=5:release=90:level=false:latency=true"


def inspect_clip(data):
    import numpy as np

    x = np.frombuffer(data, dtype="<i2").astype(float) / 32768
    if len(x) < RATE // 9 or np.max(np.abs(x)) > 0.997 or abs(x.mean()) > 0.045:
        raise ValueError("clipped, biased or short speech")
    rms = float(np.sqrt(np.mean(x * x)))
    if not 0.009 < rms < 0.31:
        raise ValueError("invalid speech level")
    if np.max(np.abs(np.diff(x))) > 1.45:
        raise ValueError("discontinuous speech")
    return rms


def envelope(samples):
    import numpy as np

    frames = samples[: len(samples) // 240 * 240].reshape(-1, 240).astype(float)
    return np.sqrt(np.mean(frames**2, axis=1))


def verify(out, root, events, key, stamp, length=6000):
    import numpy as np

    decoded = root / "master.raw"
    report = measure(out / "lesson.mp4", decoded)
    if abs(report["integrated_lufs"] - TARGET) > 1.5 or report["true_peak_dbtp"] > -0.5:
        raise ValueError("unsafe master")
    audio = np.memmap(decoded, dtype="<i2", mode="r")
    whole = length // 10 * RATE + length % 10 * (RATE // 10)
    if abs(len(audio) - whole) > RATE * 0.05:
        raise ValueError("audio length")
    cues = (out / "lesson.srt").read_text().strip().split("\n\n")
    expected = []
    correlations = []
    mandarin = {}
    import wave

    with wave.open(str(root / "speech.wav"), "rb") as wav:
        if wav.getnframes() != whole:
            raise ValueError("mix length")
    mix = np.memmap(
        root / "speech.wav",
        dtype="<i2",
        mode="r",
        offset=(root / "speech.wav").stat().st_size - whole * 2,
    )
    for start, stop, end, _, line in events:
        a, b, c = (v * (RATE // 10) for v in [start, stop, end])
        x = audio[a:b]
        inspect_clip(x)
        # Only the planned instrumental score may occupy a response slot.
        expected_level = envelope(mix[b + 1200 : c - 1200])
        heard = envelope(audio[b + 1200 : c - 1200])
        if np.any(heard > expected_level * 1.8 + 100) or (
            end - stop >= 40 and np.max(heard) > 1100
        ):
            raise ValueError("speech in pause")
        original = np.fromfile(root / key(line), dtype="<i2")
        if line.phrase:
            mandarin.setdefault(line.text, {})[line.style] = x
        if not 0 <= len(x) - len(original) < RATE // 10:
            raise ValueError("cue drift")
        score = float(
            np.corrcoef(
                envelope(np.pad(original, (0, len(x) - len(original)))), envelope(x)
            )[0, 1]
        )
        if not np.isfinite(score) or score < 0.92:
            raise ValueError("AAC alignment")
        correlations.append(score)
        expected.append(f"{stamp(start)} --> {stamp(stop)}")
        if end - stop >= 40:
            expected.append(f"{stamp(stop)} --> {stamp(end)}")
    if [cue.splitlines()[1] for cue in cues] != expected:
        raise ValueError("subtitle drift")
    errors = [
        contour_error(pair["model"], pair["slow"])
        for pair in mandarin.values()
        if "slow" in pair and "model" in pair
    ]
    if len(errors) < 2 or max(errors) > 1.5:
        raise ValueError("Mandarin pitch drift")
    report.update(
        worst_median_pitch_shift_semitones=round(max(errors), 3),
        lines=len(events),
        subtitle_cues=len(expected),
        minimum_envelope_correlation=round(min(correlations), 4),
        turns=sum(end - stop >= 40 for _, stop, end, _, _ in events),
        max_rounding_ms=100,
        mandarin_clips=len({line.text for *_, line in events if line.phrase}),
        sample_rate=RATE,
    )
    (out / "audio-qa.json").write_text(json.dumps(report, indent=2))
    print("audio verified", json.dumps(report), flush=True)


def pitch_curve(data):
    """F0 by normalized autocorrelation of voiced 40 ms frames, in semitones."""
    import numpy as np

    x = np.frombuffer(data, dtype="<i2").astype(float)
    frames = np.lib.stride_tricks.sliding_window_view(x, 960)[::240]
    frames = frames - frames.mean(axis=1, keepdims=True)
    energy = np.sum(frames**2, axis=1)
    frames = frames[energy > energy.max() * 0.018]
    if not len(frames):
        raise ValueError("unvoiced recording")
    corr = np.fft.irfft(abs(np.fft.rfft(frames, 2048)) ** 2)[:, :361]
    corr /= corr[:, :1]
    lags = np.arange(75, 359)
    peaks = (corr[:, lags] > corr[:, lags - 1]) & (corr[:, lags] >= corr[:, lags + 1])
    score = peaks * corr[:, lags]
    voiced = score.max(axis=1) > 0.38
    f0 = RATE / lags[score.argmax(axis=1)[voiced]]
    if len(f0) < 3:
        raise ValueError("insufficient voiced frames")
    return np.interp(
        np.linspace(0, 1, 16), np.linspace(0, 1, len(f0)), 12 * np.log2(f0)
    )


def contour_error(normal, slow):
    import numpy as np

    return float(np.median(np.abs(pitch_curve(normal) - pitch_curve(slow))))
