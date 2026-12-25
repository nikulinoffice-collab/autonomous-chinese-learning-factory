"""Does a Chinese phrase sound like its text? A small free recogniser listens to every new recording, offline."""

import json
import os
import re
import sys
from pathlib import Path

from .studio import RATE

LIGHT = 5


def engine(assets):
    import sherpa_onnx

    return sherpa_onnx.OfflineRecognizer.from_paraformer(str(assets / "hear.onnx"), str(assets / "hear.txt"), num_threads=1)


def heard(model, data):
    """The characters that the recogniser writes down."""
    import numpy as np

    x = np.frombuffer(data, dtype="<i2").astype(float) / 32768
    x = np.concatenate([np.zeros(RATE // 3), x, np.zeros(RATE // 3)])
    n = len(x) * 16000 // RATE
    stream = model.create_stream()
    stream.accept_waveform(16000, np.interp(np.arange(n) * RATE / 16000, np.arange(len(x)), x).astype(np.float32))
    model.decode_stream(stream)
    return "".join(re.findall("[一-鿿]", stream.result.text))


def same(py, text):
    """The same syllables, whatever characters were written: 她 and 他 sound alike."""
    from pypinyin import Style, pinyin
    from pypinyin.contrib.tone_convert import to_normal

    said = [to_normal(s) for s in py.split()]
    ways = [pinyin(c, style=Style.NORMAL, heteronym=True)[0] for c in text]
    return len(said) == len(ways) and all(s in w for s, w in zip(said, ways))


def shape(data, tone):
    """What is wrong with the melody of a single syllable, None when it fits. Limits: 70 native recordings, December 25."""
    import numpy as np

    from .audio_qc import pitch_curve

    curve = pitch_curve(data)
    curve = curve - np.median(curve)
    # A creaky voice jumps by an octave, such points say nothing about the tone. Only a falling tone really goes that low.
    curve = curve[(curve < 9) & (curve > (-16 if tone == 4 else -9))]
    if len(curve) < 8:
        return None
    k = max(2, len(curve) // 5)
    start, end, low = curve[:k].mean(), curve[-k:].mean(), np.sort(curve)[:2].mean()
    fits = {
        1: abs(end - start) < 3.5,
        2: end - low > 1.5,
        3: start - low > 0.8 and end - start < 3,
        4: start - end > 1.5,
    }.get(tone, True)
    return None if fits else f"not tone {tone}"


def problem(py, text, data):
    """Why the recording is not good enough, None when it is."""
    from .tones import pronounced

    syllables = py.split()
    if len(text) > len(syllables):
        return f"extra syllable, heard {text}"
    if len(syllables) == 1:
        # Without a sentence the recogniser guesses the character, so the melody decides.
        return shape(data, pronounced(py)[0])
    return None if same(py, text) else f"heard {text or 'nothing'}"


def main(root):
    from .yunxi import path_for

    model = engine(Path(os.getenv("MANDARIN_ASSETS", "/opt/mandarin")))
    out = {}
    for z, py in json.loads((root / "hearing.json").read_text()).items():
        data = path_for(root, z).with_suffix(".try").read_bytes()
        why = problem(py, heard(model, data), data)
        if why:
            out[z] = why
    (root / "heard.json").write_text(json.dumps(out, ensure_ascii=False))


if __name__ == "__main__":
    main(Path(sys.argv[1]))
