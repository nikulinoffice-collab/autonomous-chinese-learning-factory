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


@pytest.mark.parametrize("attempt", [0, 1, 2])
def test_silence_asks_for_a_new_lesson_twice(markers, tmp_path, attempt):
    """The same words and speech would fail the same way on every run."""
    job = Mock(state={"timing18": True, "correction": {"attempt": attempt}}, stage="timing")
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
        ops = [c.args[0] for c in job.call.call_args_list]
        assert ops == (["timing18", "timing"] if attempt < 2 else ["timing18"])
        assert job.stage == ("timing" if attempt < 2 else "timing_hold")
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


def test_impossible_estimate_asks_for_a_new_text(markers, tmp_path):
    job = Mock(state={}, stage="yunxi")
    token = recovery.current.set(job)
    try:
        with (
            patch.object(directed, "estimate", side_effect=directed.TimingEstimate(4, -12.4)),
            pytest.raises(ValueError, match="timing estimate 4"),
        ):
            directed.render_directed(tmp_path, 2, markers, "stub", [])
        job.call.assert_called_once_with("timing", issue="section overflow 4 -12")
    finally:
        recovery.current.reset(token)


def test_which_lengths_need_a_whole_new_lesson():
    # An example is only proved together with its rule, so it is never edited alone.
    assert all(timing.rewrites(f"section overflow {i} -4") for i in (5, 6, 9))
    assert timing.rewrites("section underfill 7 65") and timing.rewrites("section overflow 3 -4")
    assert not timing.rewrites("section overflow 7 -4")


@pytest.mark.parametrize("issue,kept", [("section underfill 3 65", False), ("section overflow 7 -9", True)])
def test_a_new_lesson_forgets_the_old_text(monkeypatch, issue, kept):
    from acl_factory import memory

    seen = []

    def generate(n, api, review):
        seen.append(api.correction)
        raise ValueError("stop here")

    monkeypatch.setattr(memory, "generate", generate)
    request = {"issue": issue, "prior": {}, "attempt": 1}
    job = Mock(n=1, history=[], state={"draft": None, "correction": request})
    with pytest.raises(ValueError, match="stop here"):
        memory.approved(job)
    assert seen == [request if kept else None]
