"""The advert of the owner's book between the two talks of the HSK 1 lessons (his decision, December 30)."""

import json

import numpy as np
import paper
import pytest
from acl_factory import advert, art, directed, distribution, memory, motion, order, recovery, written
from acl_factory.lesson_v2 import lesson_script
from test_whole_release import ready  # noqa: F401
from test_written_lessons import Job, LESSONS, factory, release  # noqa: F401


def recorded(base):
    return json.loads(base.backup["script.json"]), json.loads(base.backup["teaching.json"]), json.loads(base.backup["roles.json"])


def made(history, monkeypatch, before=False):
    base = paper.Database(history)
    with monkeypatch.context() as m:
        if before:
            m.setattr(advert, "belongs", lambda n, plan: False)
        assert recovery.process(base.store(), paper.autonomous.build) == f"verified {len(history) + 1}"
    return base


def test_the_advert_stands_between_the_talks_and_the_lesson_stays_the_same(ready, monkeypatch):  # noqa: F811
    plain, base = made([], monkeypatch, before=True), made([], monkeypatch)
    old, _, _ = recorded(plain)
    rows, teaching, roles = recorded(base)
    own = [k for k, x in enumerate(rows) if x["direction"] == advert.STYLE]
    assert [rows[k]["spoken"] for k in own] == [x.text for x in advert.LINES] and own == [*range(own[0], own[-1] + 1)]
    assert rows[own[0] - 1]["section"] == "Part 1: Speak" and rows[own[-1] + 1]["section"] == "Part 2: Listen"
    assert teaching == json.loads(plain.backup["teaching.json"])  # the reports of the lesson know nothing about it
    begins, more = advert.length(rows)
    assert 9 <= more <= 16
    assert [{**x, "start": 0, "speech_end": 0} for x in rows if x["direction"] != advert.STYLE] == [{**x, "start": 0, "speech_end": 0} for x in old]
    assert [round(x["start"] - (more if x["start"] > begins else 0), 1) for x in rows if x["direction"] != advert.STYLE] == [x["start"] for x in old]
    # No hole and no overlap in the video.
    assert all(round(a["speech_end"] + a["pause"], 1) == b["start"] for a, b in zip(rows, rows[1:]))
    assert roles["qa"]["timeline"] and all(roles["qa"].values())


def test_chapters_under_the_video_start_where_the_parts_start(ready, monkeypatch):  # noqa: F811
    base = made([], monkeypatch)
    rows, teaching, _ = recorded(base)
    snippet, _ = distribution.metadata(1, teaching, rows, None, [])
    second = int(next(x["start"] for x in rows if x["section"] == "Part 2: Listen"))
    assert f"{second // 60:02}:{second % 60:02} Part 2: Listen" in snippet["description"]
    assert "Our book" not in snippet["description"] and "https://payhip.com/b/GPVmp" in snippet["description"]


def test_old_and_new_releases_come_back_from_the_backup(ready, monkeypatch):  # noqa: F811
    for before in (True, False):
        base = made([], monkeypatch, before)
        distribution.rebuild(base.store(), 1, base.backup)


def test_only_the_lessons_of_the_book(factory):  # noqa: F811
    assert advert.belongs(1, {"method": 2}) and advert.belongs(105, {"method": 2})
    assert not advert.belongs(106, {"method": 2}) and not advert.belongs(1, None) and not advert.belongs(1, {"method": 1})
    assert order.of({"method": 2}) is order.TALKS


def test_the_voice_has_room_for_the_advert(factory):  # noqa: F811
    """Cloudflare gives a lesson aura.LIMIT characters, the advert included."""
    from acl_factory.aura import LIMIT

    factory.setattr(written, "seal", lambda lesson: lesson.get("read"))
    history, most = [], 0
    for lesson in LESSONS[:105]:
        job = Job(history)
        unit = memory.approved(job)[0]
        lines = {(x.speaker, directed.aloud(x.text)) for b in [*lesson_script(job.n, unit), advert.LINES] for x in b if not x.phrase}
        most = max(most, sum(len(t) for _, t in lines))
        assert most <= LIMIT, job.n
        history = [*history, release(unit, job)]
    print("most characters", most)


def rows_and_clips(size=20):
    # A quiet noise with words: the borders are searched in it.
    clip = (np.random.default_rng(1).normal(0, 1500, size * directed.UNIT)).astype("<i2").tobytes()
    events = advert.place([(0, 10, 20, 4, None), (20, 30, 40, 5, None)], [size] * 5)
    return events, [clip] * 5


def test_nothing_overlaps_and_the_second_talk_waits():
    events, _ = rows_and_clips()
    assert all(a[2] == b[0] for a, b in zip(events, events[1:]))
    assert events[-1][0] == 20 + 5 * 20 + sum(advert.RESTS) and events[-1][3] == 5


@pytest.mark.parametrize("step", (1, 2))
def test_every_picture_is_drawn(step, monkeypatch):
    monkeypatch.setattr(art, "CURRENT_THEME", "tea")
    events, clips = rows_and_clips()
    shown = []
    real = art.label
    monkeypatch.setattr(art, "label", lambda d, at, text, *a, **k: (shown.append(text), real(d, at, text, *a, **k)))
    rows = events[1:-1]
    ticks = [k for k, im in advert.shots(rows, clips, motion.FPS, step) if im.size == (1280, 720)]
    assert ticks == [*range(rows[0][0] * motion.FPS // 10, rows[-1][2] * motion.FPS // 10, step)]
    assert {"What you get", advert.PRICE, "Based on official HSK 3.0 sources"} <= {*shown}
    assert "Independent" in " ".join(shown)
    assert art.CURRENT_THEME == "tea"


def test_the_price_is_never_spoken():
    assert not any("9.99" in x.text or "€" in x.text for x in advert.LINES)
    assert directed.aloud(advert.LINES[3].text) == "Based on official HSK three point zero sources."
