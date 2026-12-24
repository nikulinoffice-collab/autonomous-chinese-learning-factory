"""Reading an answer of a model. No API."""

import pytest

from acl_factory import repair


def test_envelope():
    p = {"limit": 8}
    with pytest.raises(ValueError):
        repair.decode('{"a":1,"a":2}')
    with pytest.raises(ValueError):
        repair.decode("[]")
    assert repair.decode('```json\n{"a":["什麼","x"]}```') == {"a": ["什么", "x"]}
    assert repair.bounds("words", p) == (1, 4)
    assert repair.bounds("dialogs", p) == (1, 10)
    assert repair.bounds("examples", {"limit": 16}) == (2, 16)
