"""The trial can ask Groq as well. No network."""

import pytest
from test_draft import AGAIN, ASK, GRAMMAR, MEET, whole
from test_starter import FINE, OK, reply, tool  # noqa: F401

from acl_factory import free_routes

pytestmark = pytest.mark.usefixtures("anygoal")

QWEN, LARGE = free_routes.REVIEWERS
SMALL = free_routes.GROQ
FREE = [f"test/{c}:free" for c in "abc"]


@pytest.fixture
def groq(tool, monkeypatch):  # noqa: F811
    monkeypatch.setenv("GROQ_API_KEY", "stub")
    waits = []
    monkeypatch.setattr(tool.time, "sleep", waits.append)
    tool.waits = waits
    return tool


def answer(sent, refuse=(), tokens="8000", **limits):
    """Every model writes and reviews well, whatever is asked."""

    def send(path, token, body):
        text, model = body["messages"][0]["content"], body["model"]
        sent.append((path, model))
        if model in refuse:
            return refuse[model], {"error": {"message": "stub"}}, {}
        out = (FINE if "Talks:" in text else ASK if "strict Mandarin teacher" in text else OK if "Independent Mandarin audit" in text
               else whole(MEET, AGAIN) if "Step 3, words:" in text else GRAMMAR)
        return 200, {"model": model, "usage": {"total_tokens": 9}, "choices": [
            {"finish_reason": "stop", "message": {"content": reply([out], text)}}]}, {"x-ratelimit-remaining-tokens": tokens, "x-ratelimit-reset-tokens": "7.66s"} | {
                "X-RateLimit-Limit-" + k: v for k, v in limits.items()}

    return send


@pytest.mark.parametrize("free", [FREE, []])
def test_groq_writes_and_another_model_reviews(groq, monkeypatch, free):
    if not free:
        monkeypatch.delenv("OPENROUTER_API_KEY")
    sent = []
    job, used, passed = groq.trial(12, answer(sent), free, thrifty=True, groq=[QWEN, LARGE, SMALL])
    data = job.data()
    assert passed and used == len(sent) == 5 and sent[0][1] == LARGE
    assert sent[0][0].startswith("/openai/") and data["reviewer"] not in {m for v in data["owners"].values() for m in v}


def test_without_groq_nothing_goes_there(groq):
    sent = []
    _, _, passed = groq.trial(12, answer(sent), FREE, thrifty=True)
    assert passed and not any(path.startswith("/openai/") for path, _ in sent)


def test_a_busy_groq_model_is_not_asked_again(groq):
    sent = []
    _, _, passed = groq.trial(12, answer(sent, {LARGE: 429}), FREE, thrifty=True, groq=[QWEN, LARGE, SMALL])
    assert passed and sum(m == LARGE for _, m in sent) == 1


def test_the_trial_waits_when_the_minute_is_used_up(groq):
    sent = []
    _, _, passed = groq.trial(12, answer(sent, tokens="100"), [], thrifty=True, groq=[QWEN, LARGE, SMALL])
    assert passed and groq.waits and all(0 < w <= groq.MINUTE for w in groq.waits)


def test_both_providers_share_one_limit(groq):
    sent = []
    _, used, passed = groq.trial(5, answer(sent, dict.fromkeys([QWEN, LARGE, SMALL], 503)), FREE, groq=[QWEN, LARGE, SMALL])
    assert not passed and used == len(sent) <= 5 and {p.startswith("/openai/") for p, _ in sent} == {True, False}


def test_only_the_three_known_groq_models_are_asked(groq, monkeypatch):
    sent = []
    monkeypatch.setattr(free_routes, "REVIEWERS", ("paid/model", "paid/other"))
    monkeypatch.setattr(free_routes, "GROQ", SMALL)
    _, used, passed = groq.trial(6, answer(sent), [], groq=["paid/model", "paid/other"])
    assert not passed and not sent and not used


@pytest.mark.parametrize("limits,paid", [({"Requests": "1000", "Tokens": "8000"}, False), ({"Requests": "500000"}, True), ({"Tokens": "250000"}, True)])
def test_a_paid_account_is_left_after_the_first_answer(groq, capsys, limits, paid):
    sent = []
    _, _, passed = groq.trial(12, answer(sent, **limits), FREE, thrifty=True, groq=[QWEN, LARGE, SMALL])
    asked = sum(path.startswith("/openai/") for path, _ in sent)
    assert passed and asked == (1 if paid else 5) and ("paid account" in capsys.readouterr().out) == paid


def test_a_broken_openrouter_list_does_not_stop_groq(groq, monkeypatch, capsys):
    sent = []
    write = answer(sent)
    lists = {"/openai/v1/models": (200, {"data": [{"id": m} for m in groq.GROQ_MODELS]}, {}), "/api/v1/models": (503, {}, {})}
    monkeypatch.setattr(groq, "fetch", lambda path, *a: lists[path] if path in lists else write(path, *a))
    monkeypatch.setattr("sys.argv", ["x"])
    groq.main()
    out = capsys.readouterr().out
    assert "openrouter is left out" in out and "REVIEWER PASSED" in out
    lists["/openai/v1/models"] = (503, {}, {})
    with pytest.raises(SystemExit, match="no free model"):
        groq.main()


def test_the_model_list_decides(groq, monkeypatch, capsys):
    rows = [{"id": QWEN}, {"id": LARGE, "active": False}, {"id": SMALL, "active": True}, {"id": "paid/model"}, "x"]
    monkeypatch.setattr(groq, "fetch", lambda path, token: (200, {"data": rows}, {}))
    assert groq.groq_models("stub") == [QWEN, SMALL]
    monkeypatch.setattr(groq, "fetch", lambda path, token: (401, {}, {}))
    assert groq.groq_models("stub") == [] and "401" in capsys.readouterr().out


def test_the_command_works_with_the_groq_key_alone(groq, monkeypatch, capsys):
    sent, write = [], None
    write = answer(sent)
    monkeypatch.delenv("OPENROUTER_API_KEY")
    monkeypatch.setattr(groq, "fetch", lambda path, *a: (200, {"data": [{"id": m} for m in groq.GROQ_MODELS]}, {}) if path.endswith("/models") else write(path, *a))
    monkeypatch.setattr("sys.argv", ["x"])
    groq.main()
    assert "REVIEWER PASSED" in capsys.readouterr().out and len(sent) == 5
    monkeypatch.delenv("GROQ_API_KEY")
    with pytest.raises(SystemExit, match="is required"):
        groq.main()


def test_each_key_goes_to_its_own_host(groq, monkeypatch):
    seen = []

    class Reply:
        status, headers = 200, {}
        read = staticmethod(lambda n: b"{}")
        __enter__ = lambda self: self
        __exit__ = lambda *a: None

    monkeypatch.setattr(groq.urllib.request, "urlopen", lambda r, timeout: seen.append((r.full_url, r.headers["User-agent"])) or Reply())
    groq.fetch("/openai/v1/models", "k")
    groq.fetch("/api/v1/models")
    assert [u for u, _ in seen] == ["https://api.groq.com/openai/v1/models", "https://openrouter.ai/api/v1/models"]
    assert "Python" not in seen[0][1]
