"""Versioned lesson context; immutable selection for cloud checkpoints."""
from dataclasses import asdict
from .curriculum import select_lesson

SCHEMA = "acl.lesson.v1"

def select_context(completed_ids):
    lesson = select_lesson(completed_ids)
    if lesson is None:
        return None
    return {"schema": SCHEMA, "lesson_id": lesson.lesson_id,
            "number": lesson.number, "topic": lesson.topic,
            "phrases": [asdict(p) for p in lesson.phrases],
            "review": list(lesson.review),
            "duration_seconds": lesson.duration_seconds,
            "explanation_language": lesson.explanation_language,
            "voice_gender": lesson.voice_gender}

def validate_context(value):
    if not isinstance(value, dict) or value.get("schema") != SCHEMA:
        raise ValueError("lesson_schema")
    number = value.get("number")
    if type(number) is not int or not 1 <= number <= 30:
        raise ValueError("lesson_number")
    expected = select_context(f"mandarin-v1-{n:02d}" for n in range(1, number))
    if expected != value:
        raise ValueError("lesson_integrity")
    return value
