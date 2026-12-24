"""The catalogue of the first course and the sound rate that every audio module shares."""

from .curriculum import select_lesson

RATE = 24000


def course():
    lessons = []
    while lesson := select_lesson([x.lesson_id for x in lessons]):
        lessons.append(lesson)
    return lessons
