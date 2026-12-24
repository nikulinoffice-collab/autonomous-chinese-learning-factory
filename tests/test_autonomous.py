from unittest.mock import Mock

import pytest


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
