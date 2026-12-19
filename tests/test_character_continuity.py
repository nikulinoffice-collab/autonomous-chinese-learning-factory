"""Preserve the approved STEP 10 designs independently of the general media manifest."""

from hashlib import sha256
import inspect
from pathlib import Path

import pytest

pytest.importorskip("PIL")
from acl_factory import art
from acl_factory.lesson_v2 import Line


def test_approved_character_design():
    # Changes here require a deliberate character review, even when standard.json is refreshed.
    source = "\n".join(inspect.getsource(f) for f in (art.dot, art.actor, art.place))
    palette = (art.INK, art.WHITE, art.PAPER, art.TEAL, art.CORAL, art.GOLD)
    assert (
        sha256((source + "".join(palette)).encode()).hexdigest()
        == "2cb0437f2f628cd4f1aa7da9d523bc0e57b00af05738f62355774531884cd296"
    )


def test_character_layers_across_course(monkeypatch):
    if not Path("/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc").exists():
        pytest.skip("install fonts-noto-cjk for the visual checks")
    original = art.place
    observed = []

    def record(
        image, mia, x, bottom, size, mouth=0, blink=False, wave=False, happy=False
    ):
        layer = art.actor(mia, mouth, blink, wave, happy, size)
        observed.append(
            (
                mia,
                x,
                bottom,
                size,
                mouth,
                blink,
                wave,
                happy,
                sha256(layer.tobytes()).digest(),
            )
        )
        original(image, mia, x, bottom, size, mouth, blink, wave, happy)

    monkeypatch.setattr(art, "place", record)
    baseline = None
    for n in range(1, 31):
        art.actor.cache_clear()
        observed.clear()
        art.poster(n)
        art.poster(n, end=True)
        assert [x[:4] for x in observed] == [
            (False, 883, 758, 410),
            (True, 1110, 774, 363),
            (False, 922, 746, 225),
            (True, 1106, 746, 208),
        ]
        for speaker in ("orpheus", "luna"):
            mia = speaker == "luna"
            for section in (0, 7, 10):
                for mouth in range(4):
                    start = len(observed)
                    art.frame(
                        n,
                        section,
                        Line("X", speaker=speaker),
                        0.5,
                        False,
                        0,
                        0,
                        0,
                        mouth,
                        mouth == 2,
                        None,
                        0.5,
                        True,
                    )
                    cast = observed[start:]
                    if section == 7:
                        assert [x[:5] for x in cast] == [
                            (False, 902, 609, 255, 0 if mia else mouth),
                            (True, 1106, 606, 238, mouth if mia else 0),
                        ]
                    else:
                        assert [x[:5] for x in cast] == [(mia, 998, 608, 336, mouth)]
        if baseline is None:
            baseline = observed.copy()
        assert observed == baseline, f"Character drift in lesson {n}"
