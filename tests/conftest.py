"""Nonlinguistic markers. No examples from current or future lessons."""

import pytest

from acl_factory.agents import Unit
from acl_factory.curriculum import Phrase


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
