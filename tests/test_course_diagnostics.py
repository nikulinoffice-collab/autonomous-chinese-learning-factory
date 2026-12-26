from runpy import run_path
from pathlib import Path

import pytest

diagnostics = run_path(str(Path(__file__).parents[1] / "tools" / "course_diagnostics.py"))


@pytest.mark.parametrize("line, expected", [
    ("你好", [2, 3]),
    ("不是", [2, 4]),
    ("一起", [4, 3]),
    ("一个", [2, 4]),
    ("第一", [4, 1]),
    ("好吗", [3, 0]),
    ("不，谢谢。", [4, 4, 0]),
])
def test_voice_and_screen(line, expected):
    _, sent, issues = diagnostics["inspect_line"](line, "Test.")
    assert sent == expected
    assert "screen_voice" not in issues


def test_long_tone_group_is_advisory():
    assert "third_group" in diagnostics["inspect_line"]("我很好。", "Test.")[2]
