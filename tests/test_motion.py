import os
from pathlib import Path

import pytest

pytest.importorskip("PIL")
pytest.importorskip("numpy")
from acl_factory import art
from acl_factory.lesson_v2 import lesson_script
from acl_factory.motion import RATE, alignment, score


def test_catalogue():
    assert art.STROKES
    for c, paths in art.STROKES.items():
        if len(c) == 1:
            assert all(len(p) >= 2 for p in paths)
    assert [art.tone(s) for s in ("ma", "mā", "má", "mǎ", "mà")] == list(range(5))


def test_all_layouts(markers):
    if not Path("/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc").exists():
        pytest.skip("install fonts-noto-cjk for the render audit")
    for p in markers.approved:
        art.SYL[p.hanzi] = p.pinyin.split()
        art.STROKES[p.hanzi] = [[(10, 10), (20, 20)]]
    for n in range(1, 31):
        assert art.poster(n).size == (1280, 720)
        assert art.poster(n, end=True).size == (1280, 720)
        for i, block in enumerate(lesson_script(n, markers)):
            for line in block:
                if not line.phrase:
                    art.wrap(line.text)
                if line.phrase and not line.hidden:
                    assert line.text in art.SYL
            if os.getenv("MM_VISUAL_AUDIT"):
                for line in block:
                    art.frame(
                        n,
                        i,
                        line,
                        0.5,
                        False,
                        0,
                        0,
                        0,
                        1,
                        False,
                        0.5 if i == 3 else None,
                        0.7,
                        True,
                    )


def test_listening_never_reveals_answer(markers):
    if not Path("/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc").exists():
        pytest.skip("install fonts-noto-cjk")
    a, b = lesson_script(1, markers)[6][1:5:3]
    assert a.hidden and b.hidden
    for practice in (True, False):

        def card(line, practice=practice):
            return art.frame(
                1, 6, line, 0.5, practice, 3, 0.6, 0, 0, False, None, 0.6, True
            )

        assert card(a).tobytes() == card(b).tobytes()


def test_music_and_words(markers):
    import numpy as np

    line = lesson_script(2, markers)[0][0]
    pcm = (np.sin(np.arange(RATE * 3) * 0.06) * 5000).astype("<i2").tobytes()
    x = score(pcm, 0, 30, 50, 0, True, False)
    assert len(x) == RATE * 10 and pcm != x[: len(pcm)]
    _, edges = alignment(pcm, line)
    assert len(edges) == len(line.text.split()) + 1
    assert edges == sorted(set(edges))
