from datetime import date, timedelta
from unittest.mock import Mock

import pytest

from acl_factory.autonomous import Denied, cycle, plan


def test_free_route():
    api = Mock()
    api.generate.return_value = "The panda forgot his favorite tea today!"
    rows, source = plan(1, api)
    assert source == api.generate.call_args.args[0] == "openrouter/free"
    assert rows[0][1] == api.generate.return_value
    api.generate.side_effect = Denied("quota")
    assert plan(2, api)[1] == "local"


def test_month_and_lost_ack():
    store = Mock()
    store.history.return_value = []
    calls = []

    def make(root, n):
        calls.append(n)
        return b"data"

    def put(name, data):
        store.history.return_value.append((name, day))
        if len(calls) == 2:
            raise TimeoutError

    store.put.side_effect = put
    for i in range(31):
        day = date(2026, 12, 1) + timedelta(days=i)
        if i == 1:
            with pytest.raises(TimeoutError):
                cycle(store, day, make)
        else:
            cycle(store, day, make)
        assert cycle(store, day, make) == "idle"
    assert calls == list(range(1, 31))


def test_gap():
    store = Mock()
    store.history.return_value = [("02.zip", date.today())]
    with pytest.raises(ValueError):
        cycle(store, date.today())
