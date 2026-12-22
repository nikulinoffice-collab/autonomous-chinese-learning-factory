"""Offline regression harness. No curriculum creation, media tools or real transport."""

import io, json, zipfile
from unittest.mock import Mock
from dataclasses import replace
import pytest
from acl_factory import (
    recovery as r,
    agents,
    memory,
    directed,
    production_team,
    yunxi,
    aura,
)
from acl_factory.gateway import Budget, Denied
from acl_factory.lesson_v2 import lesson_script
from acl_factory.tones import tone
from acl_factory.studio import course


def archive(n=2, broken=False):
    data = io.BytesIO()
    files = {x: b"X" for x in r.FILES}
    files["run.json"] = json.dumps(dict(number=n, publication=False, format=12))
    files["review.json"] = json.dumps(
        dict(
            lesson=course()[n - 1].lesson_id,
            status="needs_approval",
            speakers=["orpheus", "luna", "zm_yunxi"],
            sha256=r.digest(b"Y" if broken else b"X"),
        )
    )
    files["teaching.json"] = json.dumps(
        dict(
            lesson=n,
            topic=course()[n - 1].topic,
            seconds=600,
            review=[],
            active=[],
            contextual=[],
            introduced=[[i, None, None] for i in range(8)],
        )
    )
    with zipfile.ZipFile(data, "w") as z:
        for k, v in files.items():
            z.writestr(k, v)
    return data.getvalue()


def job():
    store = Mock()
    store.history.return_value = [("01.zip", "2026-12-17")]
    j = r.Job(
        store,
        dict(
            history=[dict(day="2026-12-17")],
            day="2026-12-18",
            previews=[],
            pending=None,
            keys=[],
            token="nonce",
        ),
    )
    j.call = Mock()
    return j


def test_invalid():
    with pytest.raises(ValueError):
        r.validate(archive(broken=True), 2)
    with pytest.raises(ValueError):
        r.validate(archive(), 3)
    with pytest.raises(zipfile.BadZipFile):
        r.validate(b"X", 2)


def test_lost_reply_and_preview_failure():
    j = job()
    j.state["pending"] = r.digest(archive())
    j.store.history.return_value.append(("02.zip", "2026-12-18"))
    j.store.request.return_value = b"X"
    with pytest.raises(ValueError, match="readback"):
        j.run(None)
    j.call.assert_not_called()
    data = archive()
    j.state["pending"] = r.digest(data)
    j.store.request.return_value = data
    j.store.preview.side_effect = TimeoutError
    assert j.run(None) == "verified 2"
    assert j.call.call_args.args == ("verify",)
    j.store.put.assert_not_called()


def test_staged_upload():
    j = job()
    data = archive()
    j.state["pending"] = r.digest(data)
    j.save("zip-00", data)
    j.call.return_value = {"data": j.call.call_args.kwargs["data"]}
    assert j.run(Mock(side_effect=AssertionError)) == "verified 2"
    j.store.put.assert_called_once_with("02.zip", data)
    j.call.return_value = {"data": "a" * 64}
    with pytest.raises(ValueError, match="checksum"):
        j.load("zip-00")


def test_busy():
    store = Mock()
    store.request.return_value = b'{"busy":true}'
    assert r.process(store, None) == "busy"
    store.history.assert_not_called()


@pytest.mark.parametrize("reason", ["length", None, "content_filter"])
def test_finish(monkeypatch, reason):
    monkeypatch.setenv("OPENROUTER_API_KEY", "fake")
    b = Budget(
        transport=Mock(
            return_value=(
                200,
                {
                    "model": "critic",
                    "choices": [
                        {"finish_reason": reason, "message": {"content": "PASS"}}
                    ],
                },
                {},
            )
        )
    )
    b.lesson_mode = True
    with pytest.raises(Denied, match="incomplete"):
        b.generate("openrouter/free", "X", 160)


def test_critic_and_repair(markers, monkeypatch):
    for k in ("ZAI_API_KEY", "GROQ_API_KEY", "CLOUDFLARE_API_TOKEN"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("OPENROUTER_API_KEY", "fake")

    def reply(m, v):
        return (
            200,
            {
                "model": m,
                "choices": [{"finish_reason": "stop", "message": {"content": v}}],
            },
            {},
        )

    parse = Mock(return_value=markers)
    monkeypatch.setattr(agents, "parse", parse)
    tx = Mock(
        side_effect=[
            reply("w", "{}"),
            reply("r", "FAIL grammar: X"),
            reply("w", '{"replacement":"Y"}'),
            reply("r", "PASS"),
        ]
    )
    agents.generate(2, Budget(tx))
    assert json.loads(parse.call_args.args[0])["grammar"] == "Y"
    assert course()[1].topic in tx.call_args.args[3]["messages"][0]["content"]
    with pytest.raises(ValueError):
        agents.generate(
            2, Budget(Mock(side_effect=[reply("w", "{}"), reply("r", "PASS...")] * 2))
        )


def test_rotation(markers):
    history = []
    for n in range(1, 31):
        mem = memory.index(history)
        picks = memory.select(n, mem)
        review = [p.hanzi for p in picks]
        active = review[:2] + review[3:]
        assert len(review) == len(set(review)) <= 5
        u = replace(markers, review=picks)
        b = lesson_script(n, u)
        directed.estimate(b)
        for z in active:
            assert any(l.text == z for i in (2, 9) for l in b[i])
        history.append(
            dict(
                record=dict(
                    introduced=[[chr(0xE000 + 8 * n + i), "x", "X"] for i in range(8)],
                    active=active,
                    review=review,
                )
            )
        )
    assert sum(bool(row["active"]) for row in mem.values()) > 56
    assert all(
        any(row["seen"] for k, row in mem.items() if ord(k) % 8 == i) for i in range(8)
    )


def test_saved_script(monkeypatch, markers, tmp_path):
    j = job()
    j.history = []
    j.n = 1
    j.state["draft"] = None
    monkeypatch.setattr(memory, "lesson_ledger", Mock())
    writer = Mock(return_value=(markers, "w", ["reviewed by r"]))
    monkeypatch.setattr(memory, "generate", writer)
    memory.approved(j)
    j.state["draft"] = j.call.call_args.kwargs["value"]
    monkeypatch.setattr(memory, "parse", Mock(return_value=markers))
    monkeypatch.setattr(
        production_team, "render_directed", Mock(side_effect=TimeoutError)
    )
    token = r.current.set(j)
    try:
        with pytest.raises(TimeoutError):
            production_team.produce(tmp_path, 1, "D")
    finally:
        r.current.reset(token)
    writer.assert_called_once()


def test_an_approved_lesson_survives_a_new_plan(monkeypatch):
    """After an update the plan may differ. The reviewed lesson is finished with its own plan."""
    from acl_factory import course_engine

    j = Mock(n=1, history=[])
    plan = {"kind": "learn", "policy": 152, "old": True}
    body, trace = {"words": []}, ["reviewed by r"]
    draft = dict(version="old", plan=plan, body=body, trace=trace, source="w",
                 binding17=memory.binding(1, [], plan, body, trace, "w"))
    j.state = {"draft": draft}
    monkeypatch.setattr(course_engine, "prepare", lambda *a: ({"kind": "learn", "new": True}, ()))
    monkeypatch.setattr(memory, "parse", lambda raw, review, used, marks: (json.loads(raw), used))
    monkeypatch.setattr(memory, "generate", Mock(side_effect=AssertionError))
    assert memory.approved(j) == ((body, plan), "w", trace)
    changes = dict(plan={**plan, "old": False}, body={"words": [1]}, trace=["w"], source="r", binding17="0",
                   review=[["茶", "chá", "tea"]], marks={"你好": "你，好"})
    for key, value in changes.items():
        j.state = {"draft": {**draft, key: value}}
        with pytest.raises(ValueError, match="stale approval"):
            memory.approved(j)


def test_an_approval_belongs_to_one_course():
    seal = lambda *shas: memory.binding(1, [{"sha": x} for x in shas], {}, {}, [], "w")  # noqa: E731
    assert len({seal(), seal("a"), seal("b"), seal("a", "b")}) == 4


def test_saved_audio(tmp_path, monkeypatch):
    monkeypatch.setattr(yunxi.subprocess, "run", Mock(side_effect=AssertionError))
    yunxi.path_for(tmp_path, "X").write_bytes(b"X")
    assert yunxi.prepare_audio(tmp_path, [])("z", "X", False) == b"X"
    j = job()
    j.load = Mock(return_value=b"X")
    monkeypatch.setattr(aura, "credentials", lambda: ("X", "X"))
    monkeypatch.setattr(aura, "inspect_clip", Mock())
    monkeypatch.setattr(aura, "RemoteLedger", Mock(side_effect=AssertionError))
    token = r.current.set(j)
    try:
        assert aura.synthesize([("luna", "X")]) == {("luna", "X"): b"X"}
    finally:
        r.current.reset(token)


def test_tones_and_schedule(markers):
    assert [tone(x) for x in "ǖǘǚǜ"] == [1, 2, 3, 4]
    b = lesson_script(2, markers)
    b[0] *= 10
    with pytest.raises(ValueError, match="timing"):
        directed.estimate(b)


def test_legacy_boundaries():
    for p in course()[0].phrases:
        normalized = r.legacy_reading(p)
        assert len(normalized.split()) == len(p.hanzi)
        assert normalized.replace(" ", "") == p.pinyin.replace(" ", "")


def test_standard_voices_only(tmp_path, markers, monkeypatch):
    from acl_factory import art

    monkeypatch.setattr(art, "register", Mock())
    monkeypatch.setattr(directed, "prepare", Mock(return_value=False))
    monkeypatch.setattr(directed, "encode", Mock(side_effect=AssertionError))
    with pytest.raises(ValueError, match="unapproved voices"):
        directed.render_directed(tmp_path, 2, markers, "X", [])
    directed.encode.assert_not_called()
