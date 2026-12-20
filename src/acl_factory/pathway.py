"""Global release identity is independent of the rotating topic catalogue."""

from dataclasses import replace
from .studio import course

CATALOG = tuple(course())


def slot(n):
    if type(n) is not int or n < 1:
        raise ValueError("lesson number")
    return (n - 1) % len(CATALOG)


def lesson_at(n):
    base = CATALOG[slot(n)]
    if n <= len(CATALOG):
        return replace(base, number=n)
    from .course_engine import target

    t = target(n - 1)
    return replace(
        base,
        number=n,
        topic=t["domain"].title() + " " + t["skill"].title(),
        phrases=(),
        review=(),
    )


def objective(n):
    if n <= len(CATALOG):
        return ""
    from .course_engine import target, brief

    return brief(target(n - 1), ())
