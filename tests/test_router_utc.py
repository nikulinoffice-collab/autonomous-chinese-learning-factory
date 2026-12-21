import time
from types import SimpleNamespace

import pytest

from acl_factory import free_routes as f
from acl_factory import gateway, lesson_budget
from acl_factory.quota import Denied, Ledger

MIDNIGHT = 1797897600


@pytest.mark.parametrize(
    ("used", "free"), [(0, 45), (7, 38), (44, 1), (45, 0), (50, 0)]
)
def test_reserve(used, free):
    assert (
        f.headroom({"status": 200, "used": used, "remaining": 50 - used, "limit": 50})
        == free
    )


def test_bad_probes_are_not_capacity():
    for value in (
        {"status": 200},
        {"status": 200, "limit": 50, "used": 0, "remaining": 51},
        {"status": 503, "limit": 50, "used": 7, "remaining": 43},
    ):
        assert not f.headroom(value)


def test_day_change_during_probe(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "test")
    times = iter([MIDNIGHT * 10**9 - 1, MIDNIGHT * 10**9])
    monkeypatch.setattr(time, "time_ns", lambda: next(times))
    monkeypatch.setattr(
        f,
        "get_metadata",
        lambda *_: (
            200,
            {
                "data": {
                    "free_model_daily_requests": {
                        "limit": 50,
                        "used": 7,
                        "remaining": 43,
                    }
                }
            },
        ),
    )
    assert not f.headroom(f.probe("openrouter"))


def test_midnight_and_minute(tmp_path):
    assert MIDNIGHT % 86400 == 0
    now = MIDNIGHT - 2
    ledger = Ledger(tmp_path / "day.db", clock=lambda: now)
    for name in ("openrouter", "zai"):
        ledger.reserve(name, 4000)
        ledger.reserve(name, 4000)
    now = MIDNIGHT
    assert (
        ledger.summary()["openrouter"]["calls"] == 0
        and ledger.summary()["zai"]["calls"] == 2
    )
    with pytest.raises(Denied):
        ledger.reserve("openrouter", 1)
    now += 61
    ledger.reserve("openrouter", 4000)


def test_recheck_before_dispatch(monkeypatch):
    api = SimpleNamespace(
        probes={
            "openrouter": {
                "sample_ms": 0,
                "remaining": 43,
                "limit": 50,
                "used": 7,
                "status": 200,
            }
        },
        calls={},
        blocked=set(),
    )
    monkeypatch.setattr(
        f, "probe", lambda *_: {"status": 200, "limit": 50, "used": 45, "remaining": 5}
    )
    with pytest.raises(Denied):
        f.check_router(api)
    assert api.blocked == {"openrouter"}


def test_preflight_even_when_locally_unavailable(monkeypatch):
    api = gateway.Budget(ledger=lesson_budget.RemoteLedger())
    api.resources = {
        "openrouter": {"ready": False, "enabled": True, "used": 45, "cap": 45}
    }
    monkeypatch.setattr(
        f, "probe", lambda *_: {"status": 200, "limit": 50, "used": 45, "remaining": 5}
    )
    assert not f.prepare(api, [f.OR], gateway.ROUTES)
    assert api.probes["openrouter"]["remaining"] == 5 and not api.calls


def test_daily_code():
    assert (
        f.rate(
            {"error": {"metadata": {"limit_source": "openrouter_free_tier_daily"}}}, {}
        )["limit_source"]
        == "openrouter_free_tier_per_day"
    )
