from datetime import date, timedelta
from unittest.mock import Mock

import pytest

from acl_factory.autonomous import Denied, cycle, plan


def test_free_route():
    api = Mock()
    api.generate.return_value = "The panda forgot his favorite tea today!"
    rows, source = plan(1, api)
    assert source == api.generate.call_args.args[0] == "openrouter/free"
    assert rows[0][1] == api.generate.return_value
    api.generate.side_effect = Denied("quota")
    assert plan(2, api)[1] == "local"


def test_month_and_lost_ack():
    store = Mock()
    store.history.return_value = []
    calls = []

    def make(root, n):
        calls.append(n)
        return b"data"

    def put(name, data):
        store.history.return_value.append((name, day))
        if len(calls) == 2:
            raise TimeoutError

    store.put.side_effect = put
    for i in range(120):
        day = date(2026, 12, 1) + timedelta(days=i)
        if i == 1:
            with pytest.raises(TimeoutError):
                cycle(store, day, make)
        else:
            cycle(store, day, make)
        assert cycle(store, day, make) == "idle"
    assert calls == list(range(1, 121))


def test_gap():
    store = Mock()
    store.history.return_value = [("02.zip", date.today())]
    with pytest.raises(ValueError):
        cycle(store, date.today())


def test_archive_pagination_and_order():
    import json
    from acl_factory.autonomous import Store

    store = Store()
    names = sorted(f"{i:02}.zip" for i in range(1, 201))
    offsets = []

    def page(method, path, body):
        offset = json.loads(body)["offset"]
        offsets.append(offset)
        return json.dumps(
            [
                {"name": name, "created_at": "2026-01-01T12:00:00Z"}
                for name in names[offset : offset + 100]
            ]
        )

    store.request = page
    assert [x[0] for x in store.history()] == [f"{i:02}.zip" for i in range(1, 201)]
    assert offsets == [0, 100, 200]
    names[100] = names[0]
    with pytest.raises(ValueError):
        store.history()


def test_storage_transient_reads_only(monkeypatch):
    from acl_factory import autonomous as a

    monkeypatch.setenv("STORAGE_HOST", "test.supabase.co")
    monkeypatch.setenv("STORAGE_WORKER_TOKEN", "0" * 64)
    sleep = Mock()
    monkeypatch.setattr(a.time, "sleep", sleep)
    conn = Mock()
    monkeypatch.setattr(a, "HTTPSConnection", conn)
    response = conn.return_value.getresponse
    store = a.Store()
    response.side_effect = [
        Mock(status=522),
        TimeoutError(),
        Mock(status=200, **{"read.return_value": b"[]"}),
    ]
    assert store.history() == []
    assert conn.return_value.close.call_count == 3
    assert [c.args[0] for c in sleep.call_args_list] == [1, 2]
    for path, body, code, count in [
        ("list/mandarin-private", b"{}", 503, 3),
        ("job", b'{"op":"get"}', 502, 3),
        ("job", b'{"op":"get"}', 409, 1),
        ("job", b'{"op":"claim"}', 522, 1),
        ("mandarin-private/01.zip", b"zip", 522, 1),
        ("list/mandarin-private", b"{}", 403, 1),
    ]:
        store.lease = "test"
        response.reset_mock()
        response.side_effect = [Mock(status=code)] * count
        with pytest.raises(RuntimeError, match=str(code)):
            store.request("POST", path, body)
        assert response.call_count == count
