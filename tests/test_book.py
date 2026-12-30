"""The book "HSK 1 in 15 Weeks", its videos and the map teach the same. The owner asked for it on December 29, 2026."""

import importlib.util
import json
import re

from test_course_map import ROOT, weeks

from acl_factory import course_map, starter, written

spec = importlib.util.spec_from_file_location("book_snapshot", ROOT / "tools/book_snapshot.py")
book = importlib.util.module_from_spec(spec)
spec.loader.exec_module(book)
BOOK = json.loads(book.SNAPSHOT.read_text("utf8"))
LESSONS = [x for n, x in written.lessons().items() if n <= 105]


def test_the_videos_say_what_the_printed_book_says():
    """A lesson of the book changes only together with the book: new text and sound there, then tools/book_snapshot.py --printed."""
    assert len(BOOK["lessons"]) == 105
    assert not book.differs(), "these lessons differ from the printed book"


def test_a_changed_line_is_noticed():
    talks = [[list(row) for row in talk] for talk in LESSONS[3]["talks"]]
    talks[0][1][0] = "工作很忙，怎么了？"  # the line before December 29
    assert book.differs([x | {"talks": talks} if x["number"] == 4 else x for x in LESSONS]) == [4]


def test_day_six_of_the_map_starts_with_the_exam_part_of_the_book():
    course = [w for w in weeks() if w["level"] == 1]
    assert {str(n): w["exam"][0][0] for n, w in enumerate(course, 1) if w["skills"]} == BOOK["day6"]
    # Listening and reading are both trained every week.
    assert all({code[0] for code, _ in w["exam"]} == {"L", "R"} for w in course)


def test_the_lines_of_the_book_are_short_and_use_only_known_words():
    """Some are longer than a model may write (starter.extend), so they are checked here."""
    known, inside = set(), {29: "电话", 57: "李"}  # the learner has met them in 打电话 and in 李明
    for x in LESSONS:
        known |= {*x.get("words", ())} | {z for z in course_map.pieces(course_map.lesson(x["number"] - 1)["rule"])}
        for line, _ in [*x["talks"][0], *x["talks"][1], *x["examples"]]:
            z = "".join(re.findall("[一-鿿]", line))
            assert starter.length(z) <= 10, (x["number"], line)
            assert starter.unknown(z, known) in ("", inside.get(x["number"])), (x["number"], line)


def test_the_map_teaches_xiao_before_a_family_name_where_the_book_does():
    """小王 is a form of HSK 1. On December 29 the map had it in HSK 5 by mistake, the book has it in week 4."""
    assert [(w["level"], n) for n, w in enumerate(weeks(), 1) if "小 before a family name" in w.get("small", "")] == [(1, 4)]


def test_final_book_dialogues():
    """Independent extraction of 840 Chinese turns from the actual 308-page final PDF."""
    from pathlib import Path

    evidence = json.loads(Path(__file__).with_name("hsk1_final_dialogues.json").read_text("utf8"))
    actual = []
    for lesson in LESSONS:
        turns = ["".join(re.findall("[一-鿿]", row[0])) for talk in lesson["talks"] for row in talk]
        assert len(turns) == 8
        h = 2166136261
        for char in "|".join(turns):
            h = ((h ^ ord(char)) * 16777619) & 0xffffffff
        actual.append(f"{h:08x}")
    assert actual == evidence["lessons"]


def test_final_book_all_shared_chinese_content_and_speaking_tasks():
    """The SHA-256 was computed independently from the actual 308-page PDF."""
    import hashlib
    from pathlib import Path

    evidence = json.loads(Path(__file__).with_name("hsk1_final_dialogues.json").read_text("utf8"))

    def han(s):
        return "".join(re.findall("[一-鿿]", s))

    def digest(value):
        return hashlib.sha256(json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()

    rows = [[x["number"], [han(z[0]) for t in x["talks"] for z in t],
             [han(z[0]) for z in x["examples"]], sorted(x.get("words", {})),
             x["title"].replace("’", "'"), x["homework"].replace("’", "'").rstrip(".")]
            for x in LESSONS]
    assert [row[0] for row in rows] == list(range(1, 106))
    assert all(len(row[1]) == 8 and len(row[2]) == 2 for row in rows)
    assert [digest(row) for row in rows] == evidence["content_lesson_sha256"]
    assert digest(rows) == evidence["content_sha256"]
