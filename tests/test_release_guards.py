"""Rules whose silent loss would show a lesson too early or spoil it."""

import json
from unittest.mock import Mock, patch

import pytest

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
    yt.inspect.return_value = {"status": {"privacyStatus": "private", "uploadStatus": "processed"}}
    d.process(yt, dict(n=2, data=job), dict(mode="scheduled", last=None), job.update, Mock(), Mock())
    (method, path, body), = [c.args for c in yt.call.call_args_list]
    assert (method, path) == ("PUT", "/youtube/v3/videos?part=status")
    assert body == {"id": "abcdefghijk", "status": {"privacyStatus": "private", "publishAt": job["at"],
                                                    "selfDeclaredMadeForKids": False, "containsSyntheticMedia": True}}


def tick(monkeypatch, *, rights="true", audit=None):
    calls, yt = [], Mock(report={"upload": True, "edit": True})
    yt.inspect.return_value = {"status": {"uploadStatus": "processed", "privacyStatus": "public"}}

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
