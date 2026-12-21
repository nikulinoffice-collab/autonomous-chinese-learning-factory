import time
import json
import subprocess
from types import SimpleNamespace
from unittest.mock import Mock
import pytest
from acl_factory import (
    autonomous,
    free_routes,
    motion,
    script_qa,
    lesson_v2,
    staged,
    memory,
    dialogue_generation,
)


def test_repetition(markers):
    b = lesson_v2.lesson_script(2, markers)
    old = lesson_v2.lesson_script(2, markers, paired=False)
    assert b[1] == old[1] and b[6] == old[6] and b[8] == old[8]
    assert script_qa.audit(2, b, markers)["echo_pairs"] == len(markers.words) + len(
        markers.sentences
    )
    assert not any(l.echo for block in old for l in block)
    assert {l.text for block in b for l in block if l.phrase} == {
        l.text for block in old for l in block if l.phrase
    }
    b[4].pop(next(i for i, line in enumerate(b[4]) if line.echo == 1))
    with pytest.raises(ValueError, match="repetition"):
        script_qa.audit(2, b, markers)


def test_timing_targets_one_line(markers):
    prior = memory.payload(markers)
    owners = {"dialogs": ["one", "two"]}
    api = SimpleNamespace(
        job=SimpleNamespace(n=3, state={"previous_owners": owners}),
        smart=True,
        version="new",
        correction=dict(prior=prior, issue="section overflow 1 -12"),
    )
    s = staged.load(api)
    s["split"] = True
    key, c, missing = dialogue_generation.plan(s)
    assert key == "dialog1" and len(missing) == 1 and s["dialogue_ok"] == 1
    assert s["contributors"] == owners and list(c["errors"].values()) == [
        "SHORTEN_HANZI"
    ]


def test_advisory_requires_explicit_pass():
    issue = dict(
        section="scene",
        index=None,
        severity="P2",
        reason="format",
        required_action="REVISE",
    )

    def check(v):
        return staged.verdict(
            json.dumps(dict(verdict=v, issues=[issue])), {"scene": ""}
        )

    assert not check("PASS")
    assert check("FAIL")
    issue["severity"] = "P1"
    with pytest.raises(ValueError):
        check("PASS")


def test_score():
    base = dict(
        sent=True, model="x", role="review", code="valid", tokens=400, epoch=time.time()
    )

    def score(*rows):
        return free_routes.weight(rows, "review", "x", "openrouter")

    assert score(base) > score(dict(base, tokens=2000))
    assert score(dict(base, code="part_pass")) == score(base)
    bad = dict(base, code="length", completion_tokens=300, reasoning_tokens=280)
    assert score(bad) < score(dict(bad, reasoning_tokens=0))
    assert score(bad, bad) is None and score(bad, base) is not None


def test_mux_retry(monkeypatch):
    run = Mock(side_effect=[subprocess.TimeoutExpired("ffmpeg", 1), None])
    monkeypatch.setattr(motion.subprocess, "run", run)
    assert (
        motion.mux_audio(["ffmpeg"]) == 1
        and run.call_args_list[0] == run.call_args_list[1]
    )


@pytest.mark.parametrize(
    "color,duration,fail",
    [("black", 3, True), ("black", 1, False), ("white", 3, False)],
)
def test_decode(tmp_path, color, duration, fail):
    video = tmp_path / "test.mp4"
    subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            f"color={color}:size=64x64:d={duration}",
            str(video),
        ],
        check=True,
    )
    if fail:
        with pytest.raises(ValueError, match="black"):
            autonomous.verify_decode(video)
    else:
        autonomous.verify_decode(video)
