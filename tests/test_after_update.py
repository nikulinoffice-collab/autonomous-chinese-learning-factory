"""A lesson approved before an update reaches the course with the plan it was reviewed with."""

import json
import zipfile
from io import BytesIO
from unittest.mock import Mock

import pytest
from test_starter import BLIND, FINE, OK, ONE, TWO, before, run, tool  # noqa: F401

from acl_factory import agents, art, course_engine, directed, distribution, memory, motion, punctuation, recovery, starter, yunxi
from acl_factory.lesson_v2 import Line, lesson_script

pytestmark = pytest.mark.usefixtures("anygoal")

MARKS = {"我是老师你呢": "我是老师，你呢"}


@pytest.fixture
def approved(tool, monkeypatch):  # noqa: F811
    """The second lesson, written and approved by the real code. Only the models are absent."""
    history = [{**x, "sha": "a" * 64, "day": "2026-12-01"} for x in before(tool, 2)]
    body = {k: v for a in TWO for k, v in a.items() if k in ("scene", "words", "grammar", "examples", "homework")}
    body["dialogs"] = TWO[1]["dialogs"] + TWO[2]["dialogs"]
    body["words"] = [[z, starter.GLOSS[z]] for z, _ in body["words"]]

    def generate(n, api, review):
        return agents.parse(json.dumps(body), review, api.course_plan, MARKS), "w", ["reviewed by r"]

    monkeypatch.setattr(memory, "generate", generate)
    monkeypatch.setattr(memory, "lesson_ledger", Mock())
    job = Mock(n=2, history=history, state={"draft": None})
    memory.approved(job)
    return history, job.call.call_args.kwargs["value"]


def update(monkeypatch, history):
    """The new version plans other words and repeats nothing."""
    plan, review = course_engine.prepare(history, memory.index(history))
    assert review
    monkeypatch.setattr(course_engine, "prepare", lambda *_: ({**plan, "starter": {"open": ["新"]}}, ()))
    monkeypatch.setattr(memory, "generate", Mock(side_effect=AssertionError("written again")))
    return review


def test_the_whole_way_to_the_course(approved, monkeypatch):
    history, draft = approved
    review = update(monkeypatch, history)
    store = Mock()
    store.history.return_value = [("01.zip", "2026-12-01")]
    state = dict(history=history, day="2026-12-23", previews=[], pending=None, keys=[], token="t", draft=draft)
    job = recovery.Job(store, state)
    job.call, job.preview = Mock(), Mock()
    seen = {}

    def make(root, n):
        u, *_ = memory.approved(job)
        seen["unit"] = u
        out = BytesIO()
        with zipfile.ZipFile(out, "w") as z:
            for name in ("script", "teaching", "review", "roles", "run"):
                z.writestr(name + ".json", "{}")
            z.writestr("lesson.srt", "x")
        return out.getvalue()

    def validate(data, n, legacy=False):
        u = seen["unit"]
        return {"models": [], "topic": u.scene, "introduced": [[p.hanzi, p.pinyin, p.gloss] for p in u.words],
                "review": [p.hanzi for p in u.review], "active": [], "contextual": [],
                "course": course_engine.evidence(u, u.plan)}

    monkeypatch.setattr(recovery, "validate", validate)
    assert job.run(make) == "verified 2"
    sent = next(c.kwargs for c in job.call.call_args_list if c.args == ("verify",))
    # The copy keeps the words that were really repeated, so the video can be made again from it.
    assert sent["backup"]["selected"] == [[p.hanzi, p.pinyin, p.gloss] for p in review] == draft["review"]
    assert seen["unit"].review == review


def test_a_pause_reaches_the_voice_the_screen_and_the_subtitles(approved, monkeypatch, tmp_path):
    history, draft = approved
    assert draft["marks"] == MARKS and "，" not in json.dumps(draft["body"], ensure_ascii=False)
    u, *_ = memory.approved(Mock(n=2, history=history, state={"draft": draft}))
    asked = yunxi.script(lesson_script(2, u))
    assert asked["我是老师你呢"][1] == "我是老师，你呢？" and asked["老师"][1] == "老师"

    phrase = next(p for p in u.sentences if p.hanzi == "我是老师你呢")
    drawn = []
    monkeypatch.setattr(art, "label", lambda d, xy, s, *a, **k: drawn.append(s))
    monkeypatch.setitem(art.SYL, phrase.hanzi, phrase.pinyin.split())
    art.vocab(Mock(), phrase, None, None, 1)
    assert "，" in drawn and "？" in drawn

    class Stop(Exception):
        pass

    line = Line(phrase.hanzi, phrase=phrase)
    monkeypatch.setattr(motion, "render", Mock(side_effect=Stop))
    monkeypatch.setattr(directed, "mastering", lambda x: "")
    (tmp_path / directed.key(line)).write_bytes(b"\x00\x20\x00\xe0" * 12000)
    with pytest.raises(Stop):
        directed.encode(tmp_path, tmp_path, 2, [(0, 10, 20, 3, line)])
    assert "我是老师，你呢？" in (tmp_path / "lesson.srt").read_text()


def test_new_pauses_are_never_spoken_by_an_old_recording(approved, monkeypatch, tmp_path):
    """The recording is found by the text with its marks."""
    history, draft = approved
    u, *_ = memory.approved(Mock(n=2, history=history, state={"draft": draft}))
    phrase = next(p for p in u.sentences if p.hanzi == "我是老师你呢")

    class Stop(Exception):
        pass

    def asked(p):
        job = Mock(stage="yunxi")
        job.load.return_value = None
        token = recovery.current.set(job)
        monkeypatch.setattr(yunxi, "prepare_audio", Mock(side_effect=Stop))
        try:
            with pytest.raises(Stop):
                directed.prepare(tmp_path, 2, [[Line(p.hanzi, phrase=p)]])
        finally:
            recovery.current.reset(token)
        return job.load.call_args.args[0]

    plain = agents.Phrase(phrase.hanzi, phrase.pinyin, phrase.gloss, "我是，老师你呢")
    assert asked(phrase) != asked(plain)
    assert punctuation.shown(plain) == "我是，老师你呢？"


@pytest.mark.parametrize("size", range(1, 17))
def test_every_length_fits_the_screen(size, monkeypatch):
    from PIL import Image, ImageDraw

    z = "双双床上装窗帘谁想听床上装窗双双"[:size]
    phrase = agents.Phrase(z, agents.reading(z), "I am here.", "")
    monkeypatch.setitem(art.SYL, z, phrase.pinyin.split())
    art.vocab(ImageDraw.Draw(Image.new("RGB", (1280, 720))), phrase, None, None, 1)


def test_the_pauses_of_the_writer_survive_all_steps(tool, monkeypatch, wordsfirst):  # noqa: F811
    """The real chain of requests: the model puts a comma, the reviewer and the lesson keep it."""
    talk = {"dialogs": [["你好！", "Hello!"], ["你好，你好吗？", "Hello! How are you?"], ["我很好，谢谢。", "I'm very well, thank you."], ["谢谢你", "Thank you."]]}
    units, generate = [], agents.generate
    monkeypatch.setattr(agents, "generate", lambda *a: units.append(generate(*a)[0]))
    data, sent, passed = run(tool, [ONE[0], talk, ONE[2], ONE[3], FINE, BLIND, OK], 1)
    assert passed and data["marks"] == {"你好你好吗": "你好，你好吗", "我很好谢谢": "我很好，谢谢"}
    assert data["body"]["dialogs"][1][0] == "你好你好吗"
    assert "你好，你好吗" in next(x for x in sent if "Talks:" in x) and "你好，你好吗" in sent[-1]
    assert {p.hanzi: p.author for p in units[-1].sentences if p.author} == data["marks"]


def test_a_video_is_made_again_with_the_same_pauses(approved, monkeypatch):
    _, draft = approved
    seen = {}

    class Stop(Exception):
        pass

    def render(out, n, u, *_, **__):
        seen["unit"] = u
        raise Stop

    monkeypatch.setattr(distribution, "check_backup", lambda b: None)
    monkeypatch.setattr("acl_factory.directed.render_directed", render)
    standard = (distribution.__file__.rsplit("/", 1)[0]) + "/standard.json"
    with open(standard) as f:
        backup = {"teaching.json": "{}", "script.json": "[]", "standard": f.read(), "draft": draft, "selected": draft["review"]}
    with pytest.raises(Stop):
        distribution.rebuild(Mock(), 2, backup)
    assert {p.hanzi: p.author for p in seen["unit"].sentences if p.author} == MARKS
