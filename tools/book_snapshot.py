"""What the printed book "HSK 1 in 15 Weeks" took from the course: tests/hsk1_book.json.

The book itself is sold and its files are not in this public repository. The snapshot keeps only
fingerprints of its lessons and the exam part that it trains on day 6 of every week.

    python tools/book_snapshot.py                 lessons whose lines differ from the printed book
    python tools/book_snapshot.py --printed DATE  after a new edition of the book: remember the lessons as they are now
"""

import argparse
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SNAPSHOT = ROOT / "tests/hsk1_book.json"
LESSONS = ROOT / "src/acl_factory/lessons/hsk1.json"


def fingerprint(lesson):
    """Everything that the learner sees both in the book and in the video. The explanations are longer in the book."""
    shared = [
        lesson["title"], [[row[:2] for row in talk] for talk in lesson["talks"]], [row[:2] for row in lesson["examples"]],
        [*lesson.get("words", ())], lesson["point"], lesson.get("broken"), lesson["homework"],
    ]
    return hashlib.sha256(json.dumps(shared, ensure_ascii=False).encode()).hexdigest()[:16]


def differs(lessons=None):
    """The numbers of the lessons that no longer say what the book says."""
    printed = json.loads(SNAPSHOT.read_text("utf8"))["lessons"]
    now = {str(x["number"]): fingerprint(x) for x in lessons or json.loads(LESSONS.read_text("utf8"))}
    return [int(n) for n in sorted({*printed, *now}, key=int) if printed.get(n) != now.get(n)]


def main():
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("--printed", metavar="DATE")
    date = args.parse_args().printed
    if not date:
        print(differs() or "the book and the lessons say the same")
        raise SystemExit(bool(differs()))
    data = json.loads(SNAPSHOT.read_text("utf8"))
    data |= {"edition": date, "lessons": {str(x["number"]): fingerprint(x) for x in json.loads(LESSONS.read_text("utf8"))}}
    SNAPSHOT.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", "utf8")


if __name__ == "__main__":
    main()
