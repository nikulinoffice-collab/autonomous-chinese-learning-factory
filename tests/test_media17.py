from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from acl_factory import aura, memory, recovery, staged, watchdog, yunxi


def test_watchdog_fences_dead_worker(monkeypatch):
    job = Mock(stage="yunxi")
    exit = Mock()
    watch = watchdog.Watchdog(job, exit)
    job.call.return_value = {"renewed": True}
    watch.beat()
    assert not watch.expired(watch.last + 110)
    assert watch.expired(watch.last + 121)
    watch.changed -= 901
    assert watch.expired(watch.last)
    watch.advance(1, 2)
    job.call.side_effect = RuntimeError("storage 409")
    monkeypatch.setattr(watch.done, "wait", lambda _: False)
    watch.monitor()
    exit.assert_called_once_with(75)


def test_yunxi_interruption(tmp_path, monkeypatch):
    def line(key):
        return SimpleNamespace(text=key, phrase=SimpleNamespace(pinyin=key))

    blocks = [[line("X"), line("Y")]]
    calls = []

    def run(cmd, **kwargs):
        assert kwargs["timeout"] <= 90
        calls.append(cmd[-1])
        if cmd[-1] == "1":
            raise TimeoutError()

    monkeypatch.setattr(yunxi.subprocess, "run", run)
    saved = []
    with pytest.raises(TimeoutError):
        yunxi.prepare_audio(tmp_path, blocks, saved.append)
    assert saved == ["X"]
    yunxi.path_for(tmp_path, "X").write_bytes(b"fixture")
    yunxi.prepare_audio(tmp_path, blocks, saved.append)
    assert saved == ["X", "Y"]
    assert calls == ["tokens", "0", "1", "tokens", "0"]


def test_budget_partition():
    rows = [("luna", "x" * n) for n in range(1, 90)]
    for slots in range(1, 8):
        parts = list(aura.batches(rows, slots))
        assert [row for part in parts for row in part] == rows and len(parts) == min(
            3, max(1, slots - 1)
        )
    with pytest.raises(aura.Denied):
        list(aura.batches(rows, 0))


def test_aura_partial_outage(monkeypatch):
    j = Mock(state={"lease17": True}, watch=None)
    j.call.return_value = {"slots": 7, "available": 6}
    j.load.return_value = None
    ledger = Mock()
    monkeypatch.setattr(aura, "RemoteLedger", lambda: ledger)
    monkeypatch.setattr(aura, "credentials", lambda: ("stub", "stub"))
    conn = Mock()
    monkeypatch.setattr(aura.http.client, "HTTPSConnection", lambda *a, **kw: conn)
    response = Mock(status=200, headers={})
    response.read.return_value = b"data"
    monkeypatch.setattr(aura, "decode", lambda data: b"test")
    conn.getresponse.side_effect = [response, TimeoutError()]
    ctx = recovery.current.set(j)
    try:
        rows = [("luna", str(i)) for i in range(6)]
        with pytest.raises(TimeoutError):
            aura.synthesize(rows)
        j.save.assert_called_once()
        ledger.reserve.assert_called_once_with("aura", 2)
        assert ledger.observe.call_args.args[1] == 503
        j.call.return_value = {"slots": 1, "available": 5}
        with pytest.raises(aura.Denied):
            aura.synthesize(rows)
        assert ledger.reserve.call_count == 1
    finally:
        recovery.current.reset(ctx)


def test_legacy_approval_fence():
    d = {"body": {}, "version": "x"}
    data = dict(
        d,
        stage="CP08",
        verdict="PASS",
        reviewer="r",
        owners={"words": ["a"], "dialogs": ["b"], "grammar": ["c"]},
    )

    def valid():
        return memory.reviewed_checkpoint(
            {"work152": [{"hash": staged.digest(data), "data": data}]}, d
        )

    assert valid()
    data["reviewer"] = "a"
    assert not valid()
    data.update(reviewer="r", version="y")
    assert not valid()
    assert memory.binding(2, [], {}, {}, [], "a") != memory.binding(
        2, [], {}, {"x": 1}, [], "a"
    )


def test_startup_does_not_consume_orphan_lease(monkeypatch):
    rpc = Mock(return_value={"verified": 1})
    monkeypatch.setattr(recovery, "request", rpc)
    assert recovery.bootstrap(None) == "ready"
    rpc.assert_called_once_with(None, "status")


def test_streaming_mode(monkeypatch, tmp_path):
    import sys

    ort = Mock()
    monkeypatch.setitem(sys.modules, "onnxruntime", ort)
    (tmp_path / "profile").write_text("stream")
    yunxi.engine(tmp_path)
    assert (
        ort.SessionOptions.return_value.graph_optimization_level
        == ort.GraphOptimizationLevel.ORT_DISABLE_ALL
    )
    (tmp_path / "profile").write_text("invalid")
    with pytest.raises(ValueError):
        yunxi.engine(tmp_path)
