import socket
import threading
from http.client import HTTPConnection

import pytest

from acl_factory import autonomous, recovery
from acl_factory.quota import Denied


@pytest.fixture
def address(monkeypatch):
    # The production entry point must build this server, so take the class from the module.
    server = autonomous.ThreadingHTTPServer(("127.0.0.1", 0), autonomous.Handler)
    threading.Thread(target=server.serve_forever, args=(0.01,), daemon=True).start()
    yield server.server_address
    server.shutdown()
    server.server_close()


def test_silent_connection_does_not_block_health(address):
    with socket.create_connection(address):
        conn = HTTPConnection(*address, timeout=3)
        conn.request("GET", "/health")
        assert conn.getresponse().status == 200
        conn.close()


def test_silent_connection_is_dropped(address, monkeypatch):
    monkeypatch.setattr(autonomous.Handler, "timeout", 0.2)
    with socket.create_connection(address, timeout=3) as conn:
        assert conn.recv(1) == b""


def run(monkeypatch, capsys, error):
    def fail(*_):
        raise error

    monkeypatch.setenv("STUDIO_VOICE", "directed")
    monkeypatch.setattr(recovery, "process", fail)
    assert autonomous.lock.acquire(False)
    autonomous.run()
    assert not autonomous.lock.locked()
    return capsys.readouterr().out


def test_quota_is_an_expected_wait(monkeypatch, capsys):
    assert run(monkeypatch, capsys, Denied("quota")) == "waiting quota\n"


def test_failure_hides_message(monkeypatch, capsys):
    out = run(monkeypatch, capsys, ValueError("sensitive"))
    assert out.startswith("failed ValueError") and "sensitive" not in out


def test_failed_stage_is_logged(monkeypatch, capsys):
    calls = []

    def request(store, op, **kw):
        calls.append((op, kw))
        return {"token": "t", "history": [], "keys": []} if op == "claim" else {}

    def fail(self, make):
        self.mark("aura")
        recovery.validate(b"", 1)

    monkeypatch.setattr(recovery, "request", request)
    monkeypatch.setattr(recovery.Job, "run", fail)
    with pytest.raises(ValueError):
        recovery.process(None, None)
    out = capsys.readouterr().out
    assert out.startswith("lesson 1 stopped aura ValueError recovery.py:")
    assert ("stage", {"token": "t", "value": "failed/aura/ValueError"}) in calls
    assert calls[-1][0] == "release"
