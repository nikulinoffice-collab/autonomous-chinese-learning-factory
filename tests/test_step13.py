from unittest.mock import Mock, patch
import pytest
from acl_factory import agents, directed, memory, recovery, gateway


def test_repair_field(markers):
    request = dict(issue="section overflow 7 -14", prior=memory.payload(markers))
    field, pos = agents.longest(request)
    assert field == "dialogs" and 4 <= pos <= 7
    request.update(issue="section underfill 11 8")
    assert agents.longest(request) == ("homework", None)


@pytest.mark.parametrize("tries", [0, 1, 2])
def test_failure_limit(markers, tmp_path, tries):
    job = Mock(state={"correction": {"attempt": tries}}, history=[])
    t = recovery.current.set(job)
    try:
        with (
            patch("acl_factory.art.register"),
            patch.object(directed, "prepare", return_value=True),
            patch.object(
                directed, "fit", side_effect=ValueError("section overflow 4 -12")
            ),
            pytest.raises(ValueError, match="overflow"),
        ):
            directed.render_directed(tmp_path, 2, markers, "stub", [])
        assert job.call.call_count == int(tries < 2)
    finally:
        recovery.current.reset(t)


def test_embedded():
    x = "1\n00:00:00,000 --> 00:00:01,000\nX\n"
    directed.check_captions(x, x.replace("\n", "\r\n"))
    for bad in ("", x.replace("01,", "02,"), x.replace("X", "Y")):
        with pytest.raises(ValueError):
            directed.check_captions(x, bad)


def test_usage(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "test")
    j = Mock()
    api = gateway.Budget(
        transport=Mock(
            return_value=(
                200,
                dict(
                    model="m",
                    choices=[dict(message={"content": "PASS"}, finish_reason="stop")],
                    usage=dict(total_tokens=32, secret=12),
                ),
                {},
            )
        )
    )
    api.role = "reviewer"
    t = recovery.current.set(j)
    try:
        api.generate("openrouter/free", "X", 160)
        data = j.call.call_args.kwargs["value"]
        assert data["tokens"] == {"total_tokens": 32} and data["model"] == "m"
    finally:
        recovery.current.reset(t)
