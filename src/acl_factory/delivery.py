"""Single Linux worker with a private, persistent volume. No background uploads."""

import argparse
import fcntl
import hashlib
import json
import os
import tempfile
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from .studio import course, render


def daily(root, day, voice):
    if (root / "PAUSE").exists():
        return "paused"
    for lesson in course():
        target = root / lesson.lesson_id
        if target.exists():
            if (target / "day").read_text() >= day:
                return "already rendered"
            continue
        with tempfile.TemporaryDirectory(dir=root) as tmp:
            package = Path(tmp) / "package"
            render(package, lesson.number, voice)
            (package / "day").write_text(day)
            package.rename(target)
        return str(target)
    return "course complete"


def fingerprint(folder):
    digest = hashlib.sha256()
    for name in ("review.json", "lesson.mp4", "lesson.srt", "cover.png"):
        digest.update(hashlib.sha256((folder / name).read_bytes()).digest())
    return digest.hexdigest()


def youtube():
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build

    creds = Credentials.from_authorized_user_file(os.environ["YOUTUBE_TOKEN_FILE"])
    return build("youtube", "v3", credentials=creds, cache_discovery=False)


def upload(folder, approval):
    from io import BytesIO

    data = (folder / "lesson.mp4").read_bytes()
    meta = json.loads((folder / "review.json").read_text())
    if (
        meta["voice"] != "kokoro"
        or meta["status"] != "needs_approval"
        or meta["lesson"] != folder.name
        or hashlib.sha256(data).hexdigest() != meta["sha256"]
        or fingerprint(folder) != approval
    ):
        raise ValueError("review required")
    journal = folder / "upload.json"
    if journal.exists():
        raise ValueError("check existing upload before any retry")
    service = youtube()
    from googleapiclient.http import MediaIoBaseUpload

    request = service.videos().insert(
        part="snippet,status",
        body={
            "snippet": {
                "title": meta["title"],
                "description": meta["description"],
                "categoryId": "27",
            },
            "status": {"privacyStatus": "private"},
        },
        media_body=MediaIoBaseUpload(
            BytesIO(data),
            mimetype="video/mp4",
            chunksize=8 * 1024 * 1024,
            resumable=True,
        ),
    )
    with journal.open("x") as f:
        json.dump({"state": "unknown", "approved": approval}, f)
        f.flush()
        os.fsync(f.fileno())
    result = None
    while result is None:
        _, result = request.next_chunk(num_retries=2)
    receipt = {"state": "uploaded", "approved": approval, "id": result["id"]}
    temp = folder / "receipt.tmp"
    temp.write_text(json.dumps(receipt))
    temp.replace(journal)
    return receipt


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("action", choices=["daily", "status", "private", "stats"])
    parser.add_argument("--voice", choices=["draft", "kokoro"], default="draft")
    parser.add_argument("--number", type=int, choices=range(1, 31))
    parser.add_argument("--approve-reviewed-package")
    args = parser.parse_args()
    root = args.root
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (root / ".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if args.action == "daily":
            print(
                daily(
                    root,
                    datetime.now(ZoneInfo("America/New_York")).date().isoformat(),
                    args.voice,
                )
            )
        elif args.action == "status":
            for folder in sorted(root.glob("mandarin-v1-*")):
                print(
                    folder.name,
                    fingerprint(folder),
                    (folder / "review.json").read_text(),
                )
                if (folder / "upload.json").exists():
                    print((folder / "upload.json").read_text())
        else:
            if not args.number:
                parser.error("--number required")
            folder = root / course()[args.number - 1].lesson_id
            if args.action == "private":
                print(upload(folder, args.approve_reviewed_package))
            else:
                video = json.loads((folder / "upload.json").read_text())["id"]
                print(
                    youtube()
                    .videos()
                    .list(part="statistics,status", id=video)
                    .execute()
                )


if __name__ == "__main__":
    main()
