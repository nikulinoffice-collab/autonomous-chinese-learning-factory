"""Global release identity is independent of the rotating topic catalogue."""

from dataclasses import replace
from .studio import course

CATALOG = tuple(course())


def slot(n):
    if type(n) is not int or n < 1:
        raise ValueError("lesson number")
    return (n - 1) % len(CATALOG)


def lesson_at(n):
    return replace(CATALOG[slot(n)], number=n)


def objective(n):
    lap = (n - 1) // len(CATALOG) + 1
    if lap == 1:
        return ""
    return (
        f"Pass {lap}. Invent a fresh subtopic and practical goal within this theme. "
        "Vary the situation and combine earlier skills with new expressions. "
    )
