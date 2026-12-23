"""The trial goes on with an unfinished lesson and stops when requests are wasted. No network."""

import json

import pytest
from test_starter import BLIND, FINE, OK, ONE, before, reply, tool  # noqa: F401

from acl_factory import model_routing

pytestmark = pytest.mark.usefixtures("anygoal", "wordsfirst")

FREE = [f"test/{c}:free" for c in "abcdefgh"]


def sender(answers, sent):
    """Answers in order. A number is a refusal of the provider."""
    answers = list(answers)

    def send(path, token, body):
        sent.append(body)
        if isinstance(answers[0], int):
            return answers.pop(0), {"category": "bad_request", "scope": "provider"}, {}
        text = reply(answers, body["messages"][0]["content"])
        return 200, {"model": body["model"], "usage": {"total_tokens": 9},
                     "choices": [{"finish_reason": "stop", "message": {"content": text}}]}

    return send


def test_the_next_trial_goes_on_where_the_last_one_stopped(tool, tmp_path):  # noqa: F811
    file, first, second = tmp_path / "lesson.json", [], []
    job, used, passed = tool.trial(5, sender([*ONE[:2], 429, 429, 429], first), FREE, state=file, thrifty=True)
    # The last requests are not spent on a writer when none would be left for the reviewer.
    assert not passed and used == len(first) == 3
    assert job.data()["body"]["words"] and json.loads(file.read_text())["trial"] == 1
    job, used, passed = tool.trial(12, sender([*ONE[2:], FINE, BLIND, OK], second), FREE, state=file, thrifty=True)
    assert passed and used == 5  # the words and the first talk were not written again
    assert job.data()["body"]["dialogs"] == ONE[1]["dialogs"] + ONE[2]["dialogs"]
    assert "Later the same day" in second[0]["messages"][0]["content"]


def test_nothing_is_lost_when_the_trial_is_killed(tool, tmp_path):  # noqa: F811
    file = tmp_path / "lesson.json"

    def killed(text):
        raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        tool.trial(9, sender([ONE[0], killed], []), FREE, state=file, thrifty=True)
    assert json.loads(file.read_text())["work152"][0]["data"]["body"]["scene"] == ONE[0]["scene"]


@pytest.mark.parametrize("text", ["[]", "{}", "words", '{"trial": 1, "course": "x", "work152": [], "performance": []}'])
def test_another_file_is_never_used_or_overwritten(tool, tmp_path, text):  # noqa: F811
    file, sent = tmp_path / "other.json", []
    file.write_text(text)
    with pytest.raises(SystemExit):
        tool.trial(9, sender(ONE, sent), FREE, state=file, thrifty=True)
    assert file.read_text() == text and not sent


def test_a_lesson_belongs_to_its_course(tool, tmp_path):  # noqa: F811
    file = tmp_path / "lesson.json"
    tool.trial(5, sender([ONE[0], 429, 429, 429, 429], []), FREE, state=file, thrifty=True)
    with pytest.raises(SystemExit, match="another course"):
        tool.trial(9, sender(ONE, []), FREE, history=before(tool, 2), state=file, thrifty=True)


def test_busy_models_end_the_trial(tool, capsys):  # noqa: F811
    sent = []
    _, used, passed = tool.trial(12, sender([429, 503, 429, 429, *ONE], sent), FREE, thrifty=True)
    assert not passed and used == len(sent) == tool.BUSY and "did not answer" in capsys.readouterr().out
    # One answer in between shows that somebody works.
    sent = []
    tool.trial(12, sender([429, 429, 429, ONE[0], 429, 429, 429, 429, *ONE], sent), FREE, thrifty=True)
    assert len(sent) == 8


def test_a_broken_connection_counts_as_no_answer(tool):  # noqa: F811
    sent = []

    def send(path, token, body):
        sent.append(body)
        raise OSError("timed out")

    tool.trial(12, send, FREE, thrifty=True)
    assert len(sent) == tool.BUSY


def test_useless_answers_end_the_trial_and_the_next_one_may_try_again(tool, tmp_path, capsys):  # noqa: F811
    file, sent = tmp_path / "lesson.json", []
    bad = {"dialogs": [["请帮我打包", "Please pack it."]] * 4}
    job, used, passed = tool.trial(12, sender([ONE[0], *[bad] * 20], sent), FREE, state=file, thrifty=True)
    assert not passed and used == 1 + tool.IDLE and "brought nothing new" in capsys.readouterr().out
    assert job.data()["stalled"] == tool.IDLE
    sent = []
    _, used, passed = tool.trial(12, sender([*ONE[1:], FINE, BLIND, OK], sent), FREE, state=file, thrifty=True)
    assert passed and used == 6


def test_models_that_must_think_only_review(tool):  # noqa: F811
    models = model_routing.Catalogue(FREE)
    models.params = {m: frozenset(("max_tokens", "response_format", "reasoning")) for m in FREE}
    models.thinking = dict.fromkeys(FREE[2:], True)
    models.review_only = {"test/b:free"}
    left = tool.usable(models, {"test/h:free"})
    assert set(left) - left.review_only == {"test/a:free"} and "test/h:free" not in left
    assert models.review_only == {"test/b:free"}  # the factory's own list stays as it is


def test_the_command_saves_the_course_and_clears_the_finished_lesson(tool, tmp_path, monkeypatch, capsys):  # noqa: F811
    file, course, sent = tmp_path / "lesson.json", tmp_path / "course.json", []
    write = sender([*ONE, FINE, BLIND, OK], sent)
    monkeypatch.setattr(tool, "fetch", lambda path, *a: (200, {"data": []}, {}) if path.endswith("/models") else write(path, *a))
    monkeypatch.setattr(model_routing, "catalogue", lambda rows: list(FREE))
    command = ["x", "--calls", "5", "--state", str(file), "--course", str(course)]
    monkeypatch.setattr("sys.argv", command)
    tool.main()
    assert file.exists() and not course.exists() and "NOT FINISHED" in capsys.readouterr().out
    tool.main()
    assert not file.exists() and len(json.loads(course.read_text())) == 1 and len(sent) == 7


def test_the_command_itself_stops_early(tool, monkeypatch, capsys):  # noqa: F811
    sent = []
    busy = sender([429] * 12, sent)
    monkeypatch.setattr(tool, "fetch", lambda path, *a: (200, {"data": []}, {}) if path.endswith("/models") else busy(path, *a))
    monkeypatch.setattr(model_routing, "catalogue", lambda rows: list(FREE))
    monkeypatch.setattr("sys.argv", ["x"])
    tool.main()
    assert len(sent) == tool.BUSY and "stopped early" in capsys.readouterr().out
