"""Rules whose silent loss would show a lesson too early or spoil it."""

import json
from unittest.mock import Mock, patch

import pytest

from types import SimpleNamespace

import numpy as np

from acl_factory import audio_qc, distribution as d, watchdog


def test_a_new_upload_is_private_and_marked_synthetic():
    yt, job = Mock(), {}
    yt.call.side_effect = [(200, {"Location": "https://www.googleapis.com/upload/a?id=1"}, None), (200, {}, b'{"id":"abcdefghijk"}')]
    d.upload(yt, job, job.update, Mock(), b"x", {"title": "T"})
    method, path, body = yt.call.call_args_list[0].args
    assert method == "POST" and "notifySubscribers=false" in path
    assert body == {"snippet": {"title": "T"}, "status": {
        "privacyStatus": "private", "selfDeclaredMadeForKids": False, "containsSyntheticMedia": True}}


def test_a_scheduled_video_stays_private_until_its_time():
    yt, job = Mock(report={"edit": True, "upload": True}), dict(video="abcdefghijk", assets=True, state="ready")
    yt.inspect.return_value = {"snippet": {"description": d.BOOK}, "status": {"privacyStatus": "private", "uploadStatus": "processed"}}
    d.process(yt, dict(n=2, data=job), dict(mode="scheduled", last=None), job.update, Mock(), Mock())
    (method, path, body), = [c.args for c in yt.call.call_args_list]
    assert (method, path) == ("PUT", "/youtube/v3/videos?part=status")
    assert body == {"id": "abcdefghijk", "status": {"privacyStatus": "private", "publishAt": job["at"],
                                                    "selfDeclaredMadeForKids": False, "containsSyntheticMedia": True}}


def tick(monkeypatch, *, rights="true", audit=None):
    calls, yt = [], Mock(report={"upload": True, "edit": True})
    yt.inspect.return_value = {"snippet": {"description": d.BOOK}, "status": {"uploadStatus": "processed", "privacyStatus": "public"}}

    def rpc(store, op, **kw):
        calls.append((op, kw))
        if op == "yt_claim":
            return dict(lease="L", mode="scheduled", refresh="r", job=dict(n=7, sha="x", data={}), audit=audit)
        return {} if op == "restore_start" else {"ok": True}

    monkeypatch.setenv("YOUTUBE_CHANNEL_ID", "test")
    monkeypatch.setenv("MM_RIGHTS_CLEARED", rights)
    with patch.object(d, "request", rpc), patch.object(d, "YouTube", return_value=yt), patch.object(d, "process") as process:
        d.tick(Mock())
    return dict(calls), process, yt


@pytest.mark.parametrize("value", ["", "false", "TRUE", "1"])
def test_nothing_is_sent_without_cleared_rights(monkeypatch, value):
    calls, process, _ = tick(monkeypatch, rights=value)
    process.assert_not_called()
    assert calls["yt_finish"]["failure"].startswith("rights_review")
    assert tick(monkeypatch)[1].called


def test_a_lesson_with_a_spoiled_copy_is_not_confirmed(monkeypatch):
    """The confirmation is what lets the database delete the only original."""
    draft = {"draft": {"trace": ["reviewed by r"]}, "standard": "s"}
    good = {**draft, "checksum": d.digest(json.dumps({"standard": "s"}, sort_keys=True).encode())}
    assert "public_check" in tick(monkeypatch, audit=dict(n=1, video="v", backup=good))[0]
    for bad in ({**good, "standard": "other"}, {**good, "draft": {"trace": ["written by w"]}}):
        calls, _, yt = tick(monkeypatch, audit=dict(n=1, video="v", backup=bad))
        assert "public_check" not in calls and yt.report["retention_hold"] == 1


def test_a_stuck_stage_is_stopped_in_time():
    assert max(watchdog.DEADLINES.values()) <= 2400
    guard = object.__new__(watchdog.Watchdog)
    for stage, seconds in {**watchdog.DEADLINES, "unknown": 600}.items():
        guard.job, guard.start, guard.changed = Mock(stage=stage), 0, 0
        guard.last = seconds
        assert guard.expired(seconds) and not guard.expired(seconds - 1)


@pytest.mark.parametrize("measured", [-20.0, -16.0, -12.5])
def test_the_master_reaches_the_target_volume(monkeypatch, measured):
    monkeypatch.setattr(audio_qc, "measure", lambda wav: {"integrated_lufs": measured})
    volume, limiter = audio_qc.mastering("x").split(",")
    assert float(volume.removeprefix("volume=").removesuffix("dB")) + measured == pytest.approx(audio_qc.TARGET, abs=0.01)
    assert limiter.startswith("alimiter=limit=0.68:")
    assert -20 < audio_qc.TARGET < -12


def test_a_changed_archive_is_never_uploaded():
    yt, store = Mock(report={"edit": True, "upload": True}), Mock()
    store.request.return_value = b"other"
    row = dict(n=2, sha=d.digest(b"approved"), data={})
    with patch.object(d, "validate"), pytest.raises(d.Stop, match="archive"):
        d.process(yt, row, dict(mode="scheduled", last=None), Mock(), Mock(), store)
    yt.call.assert_not_called()


RATE, SPEECH = 24000, 24000


def voice(pitch, loud=0.1):
    """One second of a hummed syllable that swells and fades."""
    t = np.arange(SPEECH) / RATE
    wave = sum(np.sin(2 * np.pi * pitch * k * t) / k for k in (1, 2, 3))
    return (wave * loud * (0.4 + np.sin(np.pi * t)) * 32767).astype("<i2")


def finished(monkeypatch, tmp_path, *, heard=None, slow=180):
    """Run the last sound check on a synthetic lesson of 600 seconds."""
    import wave

    clips = {"a": voice(180), "b": voice(200), "a slow": voice(slow), "b slow": voice(200)}
    lines = {k: SimpleNamespace(text=k[0], phrase=True, style="slow" if "slow" in k else "model") for k in clips}
    mix, events = np.zeros(600 * RATE, "<i2"), []
    for i, (name, clip) in enumerate(clips.items()):
        mix[i * 5 * RATE : i * 5 * RATE + SPEECH] = clip
        clip.tofile(tmp_path / name)
        events.append((i * 50, i * 50 + 10, i * 50 + 30, 0, lines[name]))
    with wave.open(str(tmp_path / "speech.wav"), "wb") as f:
        f.setparams((1, 2, RATE, 0, "NONE", ""))
        f.writeframes(mix.tobytes())
    stamp = str
    (tmp_path / "lesson.srt").write_text("\n\n".join(f"{i}\n{a} --> {b}\nx" for i, (a, b, *_) in enumerate(events)))
    if heard is not None:
        mix[:SPEECH] = heard

    def measure(path, decoded):
        mix.tofile(decoded)
        return {"integrated_lufs": audio_qc.TARGET, "true_peak_dbtp": -2.0}

    monkeypatch.setattr(audio_qc, "measure", measure)
    names = {id(line): name for name, line in lines.items()}
    audio_qc.verify(tmp_path, tmp_path, events, lambda line: names[id(line)], stamp)


def test_the_finished_sound_matches_the_recorded_voices(monkeypatch, tmp_path):
    finished(monkeypatch, tmp_path)
    assert (tmp_path / "audio-qa.json").exists()
    with pytest.raises(ValueError, match="AAC alignment"):
        finished(monkeypatch, tmp_path, heard=voice(180)[::-1] // 2 + np.roll(voice(180), 9000) // 2)


def test_a_slow_take_keeps_the_tone(monkeypatch, tmp_path):
    with pytest.raises(ValueError, match="pitch drift"):
        finished(monkeypatch, tmp_path, slow=230)


def test_the_owner_can_stop_a_release_at_any_moment(monkeypatch):
    """The pause is asked again right before anything is sent."""
    monkeypatch.setenv("YOUTUBE_CHANNEL_ID", "test")
    monkeypatch.setenv("MM_RIGHTS_CLEARED", "true")
    yt, calls = Mock(report={"upload": True, "edit": True}), {}
    yt.inspect.return_value = {"snippet": {"description": d.BOOK}, "status": {"uploadStatus": "processed", "privacyStatus": "private"}}
    for allowed in (False, True):
        def rpc(store, op, allowed=allowed, **kw):
            calls[op] = kw
            if op == "yt_claim":
                job = dict(n=7, sha="x", changed=None, data=dict(video="abcdefghijk", assets=True, state="ready"))
                return dict(lease="L", mode="scheduled", refresh="r", job=job, last=None)
            return {} if op == "restore_start" else {"ok": op != "yt_guard" or allowed}

        with patch.object(d, "request", rpc), patch.object(d, "YouTube", return_value=yt):
            d.tick(Mock())
        assert yt.call.called == allowed
        assert (calls["yt_finish"].get("failure") or "").startswith("paused") == (not allowed)
