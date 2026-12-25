"""The finished lesson against the rules of the archive, the database and the restore (owner's question, December 25: will the changes
made for the first video work for all 1750). Before, these rules knew only the lessons of the models:
the factory would have refused 1048 finished lessons for the number of answers and 622 for the length of the opening."""

import json
from unittest.mock import Mock

import paper
import pytest
from acl_factory import memory, recovery, written
from test_written_lessons import factory  # noqa: F401


@pytest.fixture
def ready(factory):  # noqa: F811
    factory.setattr(written, "seal", lambda lesson: lesson.get("read"))
    paper.install(factory)


def test_the_first_lessons_reach_the_archive_and_come_back_from_the_backup(ready):
    # Lesson 1 teaches 呢 inside 你呢, lesson 5 repeats: its words are known only after it is approved.
    history = []
    for n in range(1, 13):
        history = paper.publish(history)
        assert len(history) == n


def test_a_lesson_approved_by_an_earlier_run_is_finished(ready, monkeypatch):
    history = []
    for _ in range(4):
        history = paper.publish(history)
    base = paper.Database(history)
    build = paper.autonomous.build

    def stopped(root, n):
        memory.approved(recovery.current.get())
        raise OSError("the worker was restarted")

    with pytest.raises(OSError):
        recovery.process(base.store(), stopped)
    assert base.draft
    base.draft = json.loads(json.dumps(base.draft))
    assert recovery.process(base.store(), build) == "verified 5"


def test_quotation_marks_leave_no_hole_in_an_english_line(monkeypatch):
    from acl_factory import art

    drawn = []
    monkeypatch.setattr(art, "label", lambda d, at, text, *a, **k: drawn.append(text))
    art.karaoke(None, "The word for “hour”.", -1)
    assert drawn == ["The", "word", "for", '"hour".']



def test_a_character_is_shown_with_the_reading_that_is_heard(monkeypatch):
    """Lesson 458 teaches 假 jià inside another word and says 假 jiǎ elsewhere. Lessons 212 and 1113 have the same with 行 and 为."""
    from acl_factory import art
    from acl_factory.curriculum import Phrase

    drawn = []
    monkeypatch.setattr(art, "SYL", {"假": ["jiǎ"]})
    monkeypatch.setattr(art, "label", lambda d, at, text, *a, **k: drawn.append(text))
    monkeypatch.setattr(art, "trace_path", lambda *a: None)
    art.vocab(Mock(), Phrase("假", "jià", "放假 · have a holiday"), -1, None, 1)
    assert "jià" in drawn and "TONE 4" in drawn and "jiǎ" not in drawn
