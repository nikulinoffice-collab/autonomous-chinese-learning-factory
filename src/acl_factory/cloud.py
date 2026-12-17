"""One encrypted SQLite snapshot per checkpoint, compare-and-swap on a dedicated branch."""
import base64
import http.client
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import zlib

BRANCH = "factory-state"
FILE = "snapshot.bin"
REPO = "nikulinoffice-collab/autonomous-chinese-learning-factory"


class StorageError(RuntimeError):
    pass


def crypt(key, data, mode):
    if len(key) != 32:
        raise StorageError("key")
    tool = Path(__file__).resolve().parents[2] / "ruflo/seal.mjs"
    result = subprocess.run(["node", str(tool), mode], input=key + data, capture_output=True,
                            timeout=15, env={k:os.environ[k] for k in ("PATH","SystemRoot") if k in os.environ})
    if result.returncode:
        raise StorageError("authentication")
    return result.stdout


def github(method, path, body=None):
    connection = http.client.HTTPSConnection("api.github.com", timeout=30)
    try:
        connection.request(method, f"/repos/{REPO}/" + path, json.dumps(body) if body else None, {
            "User-Agent":"ACLFactory", "Authorization":"Bearer " + os.environ["GH_TOKEN"],
            "Content-Type":"application/json"})
        response = connection.getresponse()
        if response.status == 404 and method == "GET":
            return None
        if response.status not in (200, 201):
            raise StorageError(f"storage_http_{response.status}")
        return json.loads(response.read(2000000))
    finally:
        connection.close()


class Remote:
    def __init__(self, path, key, api=github):
        self.path, self.key, self.api = path, key, api
        self.sha = None
        self.ready = False

    def restore(self, bootstrap=False):
        result = self.api("GET", f"contents/{FILE}?ref={BRANCH}")
        if result is None:
            if not bootstrap or self.api("GET", "git/ref/heads/" + BRANCH) is not None:
                raise StorageError("missing_snapshot")
        else:
            sealed = base64.b64decode(result["content"])
            data = zlib.decompress(crypt(self.key, sealed, "open"))
            if not data.startswith(b"SQLite format 3"):
                raise StorageError("format")
            self.path.write_bytes(data)
            db = sqlite3.connect(self.path)
            try:
                if db.execute("PRAGMA quick_check").fetchone()[0] != "ok":
                    raise StorageError("integrity")
            finally:
                db.close()
            self.sha = result["sha"]
        self.ready = True

    def checkpoint(self):
        if not self.ready:
            raise StorageError("unavailable")
        self.ready = False  # after ambiguous write or conflict, fail closed until a fresh restore
        db = sqlite3.connect(self.path)
        try:
            snapshot = zlib.compress(db.serialize(), 6)
        finally:
            db.close()
        if len(snapshot) > 950000:
            raise StorageError("capacity")
        content = base64.b64encode(crypt(self.key, snapshot, "seal")).decode()
        if self.sha:
            result = self.api("PUT", "contents/" + FILE, {"branch":BRANCH, "sha":self.sha,
                              "content":content,"message":"Checkpoint encrypted integration state"})
            self.sha = result["content"]["sha"]
        else:
            blob = self.api("POST","git/blobs",{"encoding":"base64","content":content})
            tree = self.api("POST","git/trees",{"tree":[{"path":FILE,"mode":"100644",
                                                        "type":"blob","sha":blob["sha"]}]})
            commit = self.api("POST","git/commits",{"message":"Initialize encrypted test state",
                                                    "tree":tree["sha"],"parents":[]})
            self.api("POST","git/refs",{"ref":"refs/heads/" + BRANCH,"sha":commit["sha"]})
            self.sha = blob["sha"]
        self.ready = True
