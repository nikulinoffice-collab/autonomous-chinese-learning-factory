import os
from pathlib import Path

import pytest

pytest.importorskip("PIL")
pytest.importorskip("numpy")
from acl_factory import art
from acl_factory.lesson_v2 import lesson_script, local_copy
from acl_factory.motion import RATE, alignment, score


def test_catalogue():
    for lesson in art.LESSONS:
        for p in lesson.phrases:
            syl = art.SYL[p.hanzi]
            assert "".join(syl) == p.pinyin.replace(" ", "")
            assert len(syl) == len(p.hanzi)
            for c in p.hanzi:
                assert all(len(path) >= 2 for path in art.STROKES[c])
    assert [art.tone(s) for s in ("ma", "mā", "má", "mǎ", "mà")] == list(range(5))


def test_all_layouts():
    if not Path("/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc").exists():
        pytest.skip("install fonts-noto-cjk for the render audit")
    for n in range(1, 31):
        assert art.poster(n).size == (1280, 720)
        assert art.poster(n, end=True).size == (1280, 720)
        for i, block in enumerate(lesson_script(n, local_copy(n))):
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


def test_listening_never_reveals_answer():
    if not Path("/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc").exists():
        pytest.skip("install fonts-noto-cjk")
    a, b = lesson_script(1, local_copy(1))[6][1:5:3]
    assert a.hidden and b.hidden
    for practice in (True, False):

        def card(line, practice=practice):
            return art.frame(
                1, 6, line, 0.5, practice, 3, 0.6, 0, 0, False, None, 0.6, True
            )

        assert card(a).tobytes() == card(b).tobytes()


def test_music_and_words():
    import numpy as np

    line = lesson_script(2, local_copy(2))[0][0]
    pcm = (np.sin(np.arange(RATE * 3) * 0.06) * 5000).astype("<i2").tobytes()
    x = score(pcm, 0, 30, 50, 0, True, False)
    assert len(x) == RATE * 10 and pcm != x[: len(pcm)]
    _, edges = alignment(pcm, line)
    assert len(edges) == len(line.text.split()) + 1
    assert edges == sorted(set(edges))
