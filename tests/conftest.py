"""Nonlinguistic markers. No examples from current or future lessons."""

import pytest

from acl_factory.agents import Unit
from acl_factory.curriculum import Phrase


@pytest.fixture
def ordinary(monkeypatch):
    """A course without the beginner plan. tests/test_starter.py covers that plan."""
    monkeypatch.setattr("acl_factory.starter.extend", lambda p, history: p)


@pytest.fixture
def markers():
    items = tuple(Phrase(chr(65 + i), "x", "X") for i in range(23))
    return Unit(
        items[:8],
        (items[8:12], items[12:16]),
        items[16:18],
        "X",
        "X",
        items[18:21],
        "X",
    )


@pytest.fixture
def anytopic(monkeypatch):
    """Old recorded first lessons are about shopping. Their other slips still must not cost requests."""
    from acl_factory import starter

    monkeypatch.setattr(starter, "newcomer", lambda p, known: False)


@pytest.fixture
def anygoal(monkeypatch):
    """First lessons recorded before the rule "names, then how are you". tests/test_talk_goals.py covers that rule."""
    monkeypatch.setattr("acl_factory.starter.off_goal", lambda p, known, part, lines: None)
    monkeypatch.setattr("acl_factory.starter.goal_words", lambda part, have: [])


@pytest.fixture
def nomap(monkeypatch):
    """A course after the last week of the map: the writer finds the topics itself. tests/test_map_lessons.py covers the map."""
    monkeypatch.setattr("acl_factory.course_map.lesson", lambda step: None)


@pytest.fixture
def wordsfirst(monkeypatch):
    """The way after three useless drafts: the words are chosen first, then the talks are written."""
    monkeypatch.setattr("acl_factory.draft.TRIES", 0)


@pytest.fixture
def onedraft(wordsfirst, monkeypatch):
    """One answer without talks is asked for first, then the words."""
    monkeypatch.setattr("acl_factory.draft.TRIES", 1)


@pytest.fixture
def eight(monkeypatch):
    """Answers recorded when a lesson held at most eight new words. The same cases with twelve: test_twelve_words."""
    from acl_factory import draft, starter

    monkeypatch.setattr(draft, "MOST", 8)
    monkeypatch.setattr(draft, "RESERVE", 1)  # three of twelve
    monkeypatch.setattr(starter, "MOST", 8)


@pytest.fixture(autouse=True)
def nobody_wrote(request, monkeypatch):
    """The way through the models is tested as if no lesson were ready. tests/test_written_lessons.py covers those that are."""
    if request.module.__name__ not in ("test_written_lessons", "test_whole_release", "test_advert"):
        monkeypatch.setattr("acl_factory.written.lessons", dict)
        monkeypatch.setattr("acl_factory.written.protected", lambda n: False)
