from unittest.mock import patch, Mock
import pytest
from acl_factory import timing, recovery, directed
from acl_factory.lesson_v2 import lesson_script


def test_measured_shortfall():
    bounds = [[t - 100, t + 100] for t in timing.TARGET]
    bounds[3][1] = 1135
    times = timing.allocate(bounds)
    assert times[3] == 1135 and sum(times) == 6000 and times[0] == 150
    assert min(times[i] - timing.TARGET[i] for i in (4, 5, 7, 8)) > 0


def test_balance_both_directions():
    bounds = [[t, t] for t in timing.TARGET]
    bounds[3] = [900, 1135]
    bounds[7] = [665, 800]
    assert timing.allocate(bounds)[7] == 665
    bounds[7] = [600, 600]
    with pytest.raises(timing.TimingError, match="underfill 3 65"):
        timing.allocate(bounds)
    bounds[3] = [1201, 1300]
    with pytest.raises(timing.TimingError, match="overflow 3 -1"):
        timing.allocate(bounds)


def test_underfill_cannot_reopen_words(markers, tmp_path):
    job = Mock(state={"timing18": True})
    token = recovery.current.set(job)
    try:
        error = timing.TimingError(3, 65, [])
        with (
            patch("acl_factory.art.register"),
            patch.object(directed, "prepare", return_value=True),
            patch.object(directed, "fit", side_effect=error),
            pytest.raises(ValueError),
        ):
            directed.render_directed(tmp_path, 2, markers, "stub", [])
        job.call.assert_called_once_with("timing18", value=error.report)
        assert job.stage == "timing_hold"
    finally:
        recovery.current.reset(token)


def test_timing_continuity(markers):
    sections = [[(x, 20) for x in block] for block in lesson_script(2, markers)]
    events = timing.plan(sections)
    assert timing.evidence(events)["total"] == 6000
    assert all(e - stop >= 40 for _, stop, e, _, x in events if x.gap >= 4)
    start, stop, end, i, line = events[4]
    events[4] = (start + 1, stop, end, i, line)
    with pytest.raises(ValueError, match="sequence"):
        timing.evidence(events)
