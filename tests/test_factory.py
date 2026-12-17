import base64
import json
import os
from pathlib import Path
import sqlite3

import pytest

from acl_factory.cloud import Remote, StorageError, crypt
from acl_factory.factory import cycle, report
from acl_factory.queue_db import Queue
from acl_factory.quota import Ledger
from acl_factory.roles import ORDER
from test_roles import fixture


def test_seal():
    key = os.urandom(32)
    blob = crypt(key, b"secret exercise", "seal")
    assert b"secret exercise" not in blob
    assert crypt(key, blob, "open") == b"secret exercise"
    with pytest.raises(StorageError):
        crypt(os.urandom(32), blob, "open")
    with pytest.raises(StorageError):
        crypt(key, blob[:-1] + bytes([blob[-1] ^ 1]), "open")


class Storage:
    value = None
    version = 0

    def __call__(self, method, path, body=None):
        if method == "GET":
            return self.value
        self.version += 1
        sha = str(self.version)
        if path == "git/blobs":
            self.value = {"sha":sha, "content":body["content"]}
        if method == "PUT":
            if self.value["sha"] != body["sha"]:
                raise StorageError("conflict")
            self.value = {"sha":sha, "content":body["content"]}
            return {"content":self.value}
        return {"sha":sha}


def test_storage_conflict(tmp_path):
    key, api = os.urandom(32), Storage()
    first, second = [Remote(tmp_path/name, key, api) for name in ("a","b")]
    with pytest.raises(StorageError):
        first.restore()
    first.restore(True)
    Queue(first.path)
    first.checkpoint()
    second.restore()
    first.checkpoint()
    with pytest.raises(StorageError):
        second.checkpoint()


@pytest.mark.skipif(not os.getenv("RUFLO_PACKAGE"), reason="requires Ruflo 3.88.0")
def test_new_worker(tmp_path):
    day = "2026-12-31"
    key, api = os.urandom(32), Storage()
    calls = []

    class Mock:
        def complete(self, route, prompt, limit):
            calls.append(route)
            return json.dumps(fixture()[["teacher","writer","reviewer"][len(calls)-1]])

    for i in range(3):
        path = tmp_path / str(i)
        remote = Remote(path, key, api)
        remote.restore(bootstrap=i==0)
        queue = Queue(path)
        cycle(queue, Ledger(path,remote.checkpoint), remote.checkpoint, day,
              pause=i==0, budget=Mock(), package=Path(os.environ["RUFLO_PACKAGE"]))
        assert len(calls) == (1 if i==0 else 3)
    assert queue.history() == [day]
    with sqlite3.connect(path) as db:
        rows = dict(db.execute("SELECT role,output FROM checkpoints ORDER BY rowid"))
    assert tuple(rows) == ORDER
    assert json.loads(rows["publisher"])["publish"] is False
    assert b"Tea shop" not in base64.b64decode(api.value["content"])
    summary = report(path, Ledger(path))
    assert "21/21" in summary and "Tea shop" not in summary
