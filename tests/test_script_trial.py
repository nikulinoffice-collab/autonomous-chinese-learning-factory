"""The trial tool runs the production writer end to end, here with canned answers."""

import importlib.util
import json
from pathlib import Path

from acl_factory import art, free_routes

LESSON = [
    {"scene": "Coffee With a Friend", "words": [["咖啡", "coffee"], ["牛奶", "milk"], ["喝", "drink"],
                                               ["加", "add"], ["热", "hot"], ["杯子", "cup"]]},
    {"dialogs": [["你要喝咖啡吗", "do you want some coffee"], ["好的谢谢你", "Yes, thank you"],
                 ["要加牛奶吗", "Would you like milk?"], ["加一点就好", "Just a little."]]},
    {"dialogs": [["我的杯子在哪", "Where is my cup?"], ["在你前面", "It's in front of you."],
                 ["咖啡还热吗", "Is the coffee still hot?"], ["很热你慢点喝", "Yes, so drink it slowly."]]},
    {"grammar": "Put the person first, then the verb and object.", "homework": "Offer a friend a drink today",
     "examples": [["我喝咖啡", "I drink coffee."], ["她不喝牛奶", "She doesn't drink milk."]]},
    {"verdict": "PASS", "issues": []},
]


def test_natural_lesson_fits_the_real_pipeline(monkeypatch, capsys, ordinary):
    spec = importlib.util.spec_from_file_location("script_trial", Path(__file__).parents[1] / "scripts/script_trial.py")
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    monkeypatch.setattr(free_routes, "prepare", free_routes.prepare)  # restored afterwards
    monkeypatch.setattr(art, "register", art.register)
    monkeypatch.setenv("OPENROUTER_API_KEY", "stub")
    for k in ("GROQ_API_KEY", "ZAI_API_KEY", "CLOUDFLARE_API_TOKEN"):
        monkeypatch.delenv(k, raising=False)
    answers = list(LESSON)

    def send(path, token, body):
        return 200, {"model": body["model"], "usage": {"total_tokens": 9},
                     "choices": [{"finish_reason": "stop", "message": {"content": json.dumps(answers.pop(0))}}]}

    result = tool.trial(8, send, [f"test/{c}:free" for c in "abcdef"])
    tool.show(*result)
    out = capsys.readouterr().out
    assert result[1:] == (5, True) and "REVIEWER PASSED" in out
    assert "A: 你要喝咖啡吗 | Do you want some coffee?" in out
