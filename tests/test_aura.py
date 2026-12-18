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
