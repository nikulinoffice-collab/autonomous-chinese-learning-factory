import json
from unittest.mock import Mock

import pytest

from acl_factory import aura
from acl_factory.directed import key
from acl_factory.lesson_v2 import Line, lesson_script


def test_course_roles(markers):
    for n in range(1, 31):
        blocks = lesson_script(n, markers)
        assert blocks[0][0].speaker == "orpheus"
        questions = [x for x in blocks[8] if x.style == "question"]
        assert questions and all(x.speaker == "luna" for x in questions)
        assert (
            sum(
                len(t)
                for v, t in {
                    (l.speaker, l.text) for b in blocks for l in b if not l.phrase
                }
            )
            <= aura.LIMIT
        )
    assert key(Line("Yes")) != key(Line("Yes", speaker="luna"))


def test_request(monkeypatch):
    ledger = Mock()
    monkeypatch.setattr(aura, "RemoteLedger", lambda: ledger)
    monkeypatch.setattr(aura, "credentials", lambda: ("a" * 32, "offline"))
    monkeypatch.setattr(aura, "decode", lambda data: data)
    conn = Mock()
    monkeypatch.setattr(aura.http.client, "HTTPSConnection", lambda *a, **kw: conn)
    response = conn.getresponse.return_value
    response.status = 200
    response.read.return_value = b"pcm"
    rows = [("orpheus", "Hello"), ("luna", "Hello")]
    assert len(aura.synthesize(rows * 2)) == 2
    ledger.reserve.assert_called_once_with("aura", 10)
    assert [json.loads(c.args[2])["speaker"] for c in conn.request.call_args_list] == [
        "orpheus",
        "luna",
    ]
    response.status = 429
    with pytest.raises(aura.Denied, match="429"):
        aura.synthesize(rows)
    assert conn.request.call_count == 3
    with pytest.raises(aura.Denied):
        aura.synthesize([("random", "Hello")])
    assert ledger.reserve.call_count == 2


def test_shared_advert_cache_does_not_reserve_again(monkeypatch):
    import base64
    from acl_factory import recovery

    data = b"test pcm"
    line = ("orpheus", "Want to practice more?")
    cache_key = "pcm-" + recovery.digest(("aura2/" + "/".join(line)).encode())
    job = Mock()
    job.state = {"advert20": [cache_key]}
    job.call.return_value = {"data": recovery.digest(data) + base64.b64encode(data).decode()}
    monkeypatch.setattr(aura, "inspect_clip", lambda raw: None)
    reserve = Mock(side_effect=AssertionError("cached audio must not reserve quota"))
    monkeypatch.setattr(aura, "credentials", reserve)
    token = recovery.current.set(job)
    try:
        assert aura.synthesize([line]) == {line: data}
    finally:
        recovery.current.reset(token)
    job.call.assert_called_once_with("advert20_get", key=cache_key)
    job.load.assert_not_called()
    reserve.assert_not_called()


def test_shared_advert_checksum_and_allowlist(monkeypatch):
    import base64
    from acl_factory import recovery

    job = Mock()
    key = "pcm-test"
    job.state = {"advert20": [key]}
    assert aura.reusable_advert(job, key)
    assert not aura.reusable_advert(job, "pcm-other")
    monkeypatch.setattr(aura, "inspect_clip", lambda raw: None)
    job.call.return_value = {"data": "0" * 64 + base64.b64encode(b"wrong").decode()}
    with pytest.raises(ValueError, match="advert cache checksum"):
        aura.load_advert(job, key)
    job.call.return_value = {"ok": True}
    aura.save_advert(job, key, b"pcm")
    job.call.assert_called_with("advert20_put", key=key, data=recovery.digest(b"pcm") + base64.b64encode(b"pcm").decode())
