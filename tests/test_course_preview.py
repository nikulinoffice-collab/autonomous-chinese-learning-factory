import io
import subprocess
from types import SimpleNamespace
import pytest
from acl_factory import autonomous, course_preview as cp
from acl_factory.quota import Denied


def test_locked_samples():
    samples = cp.plan()
    assert [r["number"] for r, *_ in samples] == [1,106,187,330,624,1314]
    assert "xing2 bu0 xing2" in samples[3][-1]
    assert "xie3 zhe0" in samples[5][-1]
    assert cp.budget(samples) == {"google":994,"aura":215,"requests_max":12}
    assert all(lines[1].pace > lines[2].repeat_pace for _,_,_,lines,_ in samples)


def test_refuse_before_spend(tmp_path, monkeypatch):
    monkeypatch.delenv("PREVIEW_FREE_CONFIRMED", raising=False)
    monkeypatch.setattr(cp.google_voice, "record", lambda *_: pytest.fail("spent"))
    with pytest.raises(Denied):
        cp.record(tmp_path, cp.plan())
    monkeypatch.setenv("PREVIEW_FREE_CONFIRMED", "true")
    monkeypatch.delenv("STORAGE_WORKER_TOKEN", raising=False)
    with pytest.raises(Denied, match="ledger"):
        cp.record(tmp_path, cp.plan())


def test_auth_and_no_delivery(monkeypatch):
    monkeypatch.setattr(cp, "_attempted", False)
    monkeypatch.setattr(cp, "_result", None)
    out = []
    handler = SimpleNamespace(path="/check-course", headers={}, send_error=out.append,
        send_response=out.append, send_header=lambda *_: None, end_headers=lambda:None, wfile=io.BytesIO())
    for k in ("CRON_SECRET","STORAGE_HOST","STORAGE_WORKER_TOKEN","ALLOW_DIAGNOSTICS"):
        monkeypatch.setenv(k,"true")
    monkeypatch.delenv("PAUSED",raising=False)
    monkeypatch.delenv("PREVIEW_FREE_CONFIRMED",raising=False)
    monkeypatch.setattr(cp, "isolated", lambda: b"mock video")
    for name in ("run","distribute"):
        monkeypatch.setattr(autonomous,name,lambda: pytest.fail("production"))
    post = lambda: autonomous.Handler.do_POST(handler)
    post()
    handler.headers["Authorization"]="Bearer true"
    post()
    monkeypatch.setenv("PREVIEW_FREE_CONFIRMED","true")
    post()
    assert out==[403,503,200]
    assert handler.wfile.getvalue()==b"mock video"
    def fail():
        raise subprocess.TimeoutExpired("preview",480)
    monkeypatch.setattr(cp,"isolated",fail)
    post()
    assert out[-1]==200
    monkeypatch.setattr(cp, "_result", None)
    monkeypatch.setattr(cp, "_attempted", False)
    post()
    assert cp._attempted
    monkeypatch.setattr(cp,"isolated",lambda: pytest.fail("unwanted retry"))
    post()
    assert out[-1]==503 and not autonomous.lock.locked()


def test_review_schedule():
    from collections import Counter
    from pathlib import Path
    from runpy import run_path
    from acl_factory import course_map
    mod=run_path(str(Path(__file__).parents[1]/"tools"/"vocabulary_review.py"))
    cards=mod["schedule"]()
    assert len({c[1] for c in cards})==len(cards)==596
    assert Counter(c[2] for c in cards)==dict(context=235,substring=250,absent=111)
    assert sum(bool(c[-1]) for c in cards)==12
    assert len({c[3][0] for c in cards})==596
    for level,w,_,days,context,_ in cards:
        assert days==[days[0]+x for x in (0,1,7,14)]
        assert all(course_map.weeks()[(n-1)//7]["level"]==level for n in days)
        if context:
            assert w in context[1]
    assert mod["workbook"](cards).count("<section ")==596
