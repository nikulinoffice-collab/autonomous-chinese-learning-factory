from acl_factory.curriculum import select_lesson
import pytest

def test_full_curriculum():
    done = []
    for n in range(1, 31):
        lesson = select_lesson(done)
        assert lesson.number == n
        assert lesson.duration_seconds == 600
        assert len(lesson.phrases) == 2
        assert all(p.hanzi and p.pinyin and p.gloss for p in lesson.phrases)
        assert lesson.review == tuple(n-d for d in (1,3,7,14) if n>d)
        assert select_lesson(done) == lesson
        done.append(lesson.lesson_id)
    assert select_lesson(done) is None

def test_unknown_identity():
    with pytest.raises(ValueError):
        select_lesson(["unknown"])
