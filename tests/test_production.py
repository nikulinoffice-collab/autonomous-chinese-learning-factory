"""Offline STEP 02 lesson contract tests; no API calls."""
import pytest
from acl_factory.production import select_context, validate_context

def test_seven_distinct_lessons():
    done = []
    for number in range(1, 8):
        lesson = select_context(done)
        assert lesson["number"] == number
        assert lesson["duration_seconds"] == 600
        assert lesson["explanation_language"] == "en-US"
        assert lesson["voice_gender"] == "male"
        assert validate_context(lesson) == lesson
        done.append(lesson["lesson_id"])
    assert len(set(done)) == 7

def test_exhausted_curriculum():
    assert select_context(f"mandarin-v1-{n:02d}" for n in range(1, 31)) is None

def test_tampering_rejected():
    lesson = select_context([])
    lesson["topic"] = "injected"
    with pytest.raises(ValueError, match="lesson_integrity"):
        validate_context(lesson)

@pytest.mark.parametrize("number", [None, 0, 31, "1", True])
def test_bad_number(number):
    lesson = select_context([])
    lesson["number"] = number
    with pytest.raises(ValueError, match="lesson_number"):
        validate_context(lesson)
