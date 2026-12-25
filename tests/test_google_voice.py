"""The Chinese voice of written lessons (owner's decision, December 25): exact readings, a check of every recording, a free limit."""

import base64
import json
import re
import struct
import urllib.error

import numpy as np
import pytest

from acl_factory import directed, google_voice, hearing, order, quota, yunxi
from acl_factory.lesson_v2 import lesson_script
from acl_factory.quota import Denied, Ledger
from test_free_length import unit_of


@pytest.fixture
def unit(monkeypatch):
    return unit_of(monkeypatch)


def sound(*pitch, seconds=0.5):
    """A hum whose pitch goes through these points, Hz."""
    n = int(24000 * seconds)
    f = np.interp(np.linspace(0, 1, n), np.linspace(0, 1, len(pitch)), pitch)
    phase = 2 * np.pi * np.cumsum(f) / 24000
    return (6000 * sum(np.sin(k * phase) / k for k in range(1, 5))).astype("<i2").tobytes()


@pytest.fixture
def google(monkeypatch, tmp_path):
    """The real sending code in front of a pretended server."""
    sent = []

    class Answer:
        def __init__(self, data):
            self.data = data

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self, n):
            return self.data

    def urlopen(request, timeout):
        sent.append((request, json.loads(request.data)))
        pcm = sound(200, 200)
        wav = b"RIFF" + bytes(32) + b"data" + struct.pack("<I", len(pcm)) + pcm
        return Answer(json.dumps({"audioContent": base64.b64encode(wav).decode()}).encode())

    monkeypatch.setenv("GOOGLE_TTS_KEY", "test-key")
    monkeypatch.setattr(google_voice.urllib.request, "urlopen", urlopen)
    ledger = Ledger(tmp_path / "quota.sqlite")
    monkeypatch.setattr(google_voice, "lesson_ledger", lambda: ledger)
    monkeypatch.setattr(google_voice, "check", lambda root, clips, lines: {})
    return sent


def test_the_reading_and_every_tone_are_given():
    """Tones as they are spoken: 你 rises before 好, the light syllable is 0, a comma keeps the tones apart."""
    assert google_voice.ssml("nǐ hǎo", "你好", "你好。") == '<speak><phoneme alphabet="pinyin" ph="ni2 hao3">你好</phoneme>。</speak>'
    out = google_voice.ssml("nǐ hǎo nǐ jiào shén me", "你好你叫什么", "你好，你叫什么？")
    assert re.findall('ph="(.*?)"', out) == ["ni2 hao3", "ni3 jiao4 shen2 me0"] and "，" in out and out.endswith("？</speak>")
    assert 'ph="nv3 er2"' in google_voice.ssml("nǚ ér", "女儿", "女儿。")
    with pytest.raises(ValueError):
        google_voice.ssml("nǐ", "你好", "你好。")


def test_a_written_lesson_speaks_with_two_google_voices(unit, google, tmp_path):
    blocks = lesson_script(1, unit)
    speak = google_voice.prepare_audio(tmp_path, blocks)
    rows = yunxi.script(blocks)
    voices = {re.sub("<.*?>|[，。？！]", "", b["input"]["ssml"]): b["voice"]["name"] for _, b in google}
    assert len(google) == len(rows) and voices["王芳你好吗"] == "cmn-CN-Wavenet-C" and voices["我很累你呢"] == "cmn-CN-Wavenet-A"
    # The key is a header, never a part of the address.
    assert all(r.get_header("X-goog-api-key") == "test-key" and "test-key" not in r.full_url for r, _ in google)
    plain, slow = speak("z", "你好", False), speak("z", "你好", True, 0.56)
    assert 1.6 < len(slow) / len(plain) < 1.95
    # Nothing is paid twice.
    google_voice.prepare_audio(tmp_path, blocks)
    assert len(google) == len(rows)


def test_a_phrase_that_sounds_wrong_gets_another_voice_and_then_stops_the_lesson(unit, google, tmp_path, monkeypatch):
    blocks = lesson_script(1, unit)
    count = len(yunxi.script(blocks))
    seen, kept = [], []

    def once(root, clips, lines):
        seen.append(tuple(clips))
        return {"王芳你好吗": "heard 王峰你好吗"} if len(google) <= count and "王芳你好吗" in clips else {}

    monkeypatch.setattr(google_voice, "check", once)
    google_voice.prepare_audio(tmp_path, blocks, kept.append)
    assert seen[-1] == ("王芳你好吗",) and google[-1][1]["voice"]["name"] == "cmn-CN-Wavenet-B" and len(kept) == count
    other = tmp_path / "other"
    other.mkdir()
    monkeypatch.setattr(google_voice, "check", lambda root, clips, lines: {z: "heard 王峰你好吗" for z in clips if z == "王芳你好吗"})
    with pytest.raises(google_voice.Mispronounced, match="王峰"):
        google_voice.prepare_audio(other, blocks)
    assert not yunxi.path_for(other, "王芳你好吗").exists()


def test_the_free_allowance_stops_the_voice_before_a_request(unit, google, tmp_path, monkeypatch):
    monkeypatch.setitem(quota.CAPS, "google", (1, 4000))
    with pytest.raises(Denied, match="quota"):
        google_voice.prepare_audio(tmp_path, lesson_script(1, unit))
    assert 0 < len(google) <= 12
    calls, units = 40, 160_000
    assert calls * 4000 == units and google_voice.BATCH <= units // calls


def test_no_key_and_a_refused_key(unit, google, tmp_path, monkeypatch):
    def refuse(request, timeout):
        raise urllib.error.HTTPError(request.full_url, 403, "no", {}, None)

    monkeypatch.setattr(google_voice.urllib.request, "urlopen", refuse)
    with pytest.raises(Denied, match="google_403") as caught:
        google_voice.prepare_audio(tmp_path, lesson_script(1, unit))
    assert "test-key" not in str(caught.value)
    monkeypatch.delenv("GOOGLE_TTS_KEY")
    with pytest.raises(Denied, match="credentials"):
        google_voice.prepare_audio(tmp_path, lesson_script(1, unit))


def test_what_the_recogniser_hears_decides():
    """Real answers of the recogniser on December 25: the slow free voice added a syllable, one Google voice said 王峰."""
    hum = sound(200, 200)
    said = lambda py, text: hearing.problem(py, text, hum)  # noqa: E731
    assert said("wǒ yě hěn lèi", "我也很累") is None and said("tā wèn lǐ míng", "他问李明") is None
    assert "extra" in said("wǒ jiào lǐ míng", "不过叫立明") and "王峰" in said("wáng fāng hěn lèi", "王峰很累")
    assert "extra" in said("nǐ", "让你") and "nothing" in said("nǐ hǎo", "")


def test_a_single_word_must_have_its_tone():
    tones = {1: sound(250, 250), 2: sound(180, 170, 260), 3: sound(200, 150, 140, 160), 4: sound(280, 240, 150)}
    for tone, data in tones.items():
        assert hearing.shape(data, tone) is None, tone
    # The free voice said 妈, 麻, 马 and 骂 almost alike.
    assert all(hearing.shape(tones[1], t) for t in (2, 3, 4)) and hearing.shape(tones[4], 1) and hearing.shape(tones[2], 4)
    assert hearing.shape(tones[1], 5) is None
    # 累 of the man falls by 13 semitones, more than an octave. That is not a creaky voice.
    assert hearing.shape(sound(290, 290, seconds=0.3) + sound(150, 134, seconds=0.15), 4) is None


def test_a_full_third_tone_may_end_high():
    """辅 of the second voice, December 25: it falls by four semitones and rises above its beginning."""
    assert hearing.shape(sound(214, 196, 170, 170, 176, 245, 270), 3) is None
    assert hearing.shape(sound(180, 170, 260), 3)


def test_a_single_syllable_gets_three_hearings_and_a_phrase_only_one(monkeypatch):
    """The recogniser wrote 第一 for a good 滴 and refused 9 of 200 good single recordings."""
    answers = []
    monkeypatch.setattr(hearing, "heard", lambda model, data: answers.pop(0))
    flat = sound(250, 250, seconds=0.25)
    answers[:] = ["第一", "低"]
    assert hearing.verdict(None, "dī", flat) is None and not answers
    answers[:] = ["第一", "第一", "第一"]
    assert "extra" in hearing.verdict(None, "dī", flat)
    answers[:] = ["低"]
    assert "too long" in hearing.verdict(None, "dī", sound(250, 250, seconds=0.9))
    answers[:] = ["这里的民族", "这里的民俗"]
    assert "民族" in hearing.verdict(None, "zhè lǐ de mín sú", flat) and len(answers) == 1


def test_old_lessons_keep_their_voice(unit, monkeypatch, tmp_path):
    from dataclasses import replace

    class Stop(Exception):
        pass

    used = []

    def stop(name):
        def f(*a):
            used.append(name)
            raise Stop
        return f

    monkeypatch.setattr(yunxi, "prepare_audio", stop("yunxi"))
    monkeypatch.setattr(google_voice, "prepare_audio", stop("google"))
    for plan in (unit.plan, {k: v for k, v in unit.plan.items() if k != "method"}):
        with pytest.raises(Stop):
            directed.prepare(tmp_path, 1, lesson_script(1, replace(unit, plan=plan)))
    assert used == ["google", "yunxi"] and order.of(unit.plan)
