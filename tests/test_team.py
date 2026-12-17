import json
import os
from pathlib import Path
import unittest
from unittest.mock import patch

from acl_factory.gateway import Budget, Denied
from acl_factory.team import run, validate, ROLES
from acl_factory.support import LessonTools

FAKE = {k + "_API_KEY": "test" for k in ("GROQ", "ZAI", "OPENROUTER")}
FAKE.update(CLOUDFLARE_ACCOUNT_ID="a"*32, CLOUDFLARE_API_TOKEN="test")


def response(text):
    return 200, {"choices":[{"message":{"content":text}}]}


@patch.dict(os.environ, FAKE)
class TeamTest(unittest.TestCase):
    @patch.dict(os.environ, {"EXA_API_KEY":"test","FIRECRAWL_API_KEY":"test",
                             "OCRSPACE_API_KEY":"test","AI_HORDE_API_KEY":"test"})
    @patch("acl_factory.support.http.client.HTTPSConnection")
    def test_support(self, conn):
        response = conn.return_value.getresponse.return_value
        response.status = 200
        response.read.side_effect = [
            b'{"results":[{"title":"Greetings","url":"https://example.org"}]}',
            b'{"data":{"markdown":"thanks"}}',
            b'{"ParsedResults":[{"ParsedText":"hello"}]}',
            b'{"id":123}']
        tools = LessonTools()
        self.assertEqual(tools.research()[0][0], "Greetings")
        with self.assertRaises(Denied):
            tools.research()
        self.assertEqual(tools.dictionary(), "thanks")
        self.assertEqual(tools.card_text(b"\x89PNG\r\n\x1a\n"), "hello")
        self.assertTrue(tools.image_account_ready())
        self.assertEqual(conn.call_count, 4)

    def test_denials_before_network(self):
        budget = Budget(lambda *args: self.fail())
        for model, content in [("haiku","x"),("glm-4.7-flashx","x"),("glm-4.7-flash","你"*1500)]:
            with self.assertRaises(Denied):
                budget.complete(model, content, 512)
        self.assertEqual(budget.calls, {})

    def test_429_reserve_once(self):
        calls = []
        def transport(host, path, key, body):
            calls.append(body["model"])
            return (429,{}) if len(calls) == 1 else response("ok")
        budget = Budget(transport)
        self.assertEqual(budget.complete("glm-4.7-flash","x",32), "ok")
        with self.assertRaises(Denied):
            budget.complete("glm-4.7-flash","x",32)
        self.assertEqual(calls, ["glm-4.7-flash","openai/gpt-oss-20b"])

    def test_reserve_then_stop(self):
        budget = Budget(lambda host, *_: (429,{}) if host == "api.groq.com" else response("ok"))
        self.assertEqual(budget.complete("openai/gpt-oss-20b","x",32), "ok")
        self.assertEqual(budget.calls, {"groq":1, "openrouter":1})
        with self.assertRaises(Denied):
            budget.generate("openrouter/free","x",32)

    def test_groq_cap(self):
        budget = Budget(lambda *_: response("ok"))
        for _ in range(2):
            budget.generate("openai/gpt-oss-20b","x",32)
        with self.assertRaisesRegex(Denied, "provider_budget"):
            budget.generate("openai/gpt-oss-20b","x",32)

    def test_billing_stop(self):
        budget = Budget(lambda *args: (402,{}))
        with self.assertRaisesRegex(Denied, "402"):
            budget.complete("glm-4.7-flash","x",32)
        self.assertEqual(budget.calls, {"zai":1})

    def test_review(self):
        with self.assertRaises(Denied):
            validate("reviewer",'{"approved":true,"correction":"xiēxie","reason":"ok"}')

    @unittest.skipUnless(os.getenv("RUFLO_PACKAGE"), "requires Ruflo 3.88.0")
    def test_handoff(self):
        outputs = [{"goal":"Greet and thank","scene":"Tea shop","phrases":["你好","谢谢"]},
                   {"turns":[{"cue":"Greet the waiter","pause":4,"answer":"你好"},
                             {"cue":"Thank the waiter","pause":4,"answer":"谢谢"}]},
                   {"approved":True,"correction":"xièxie","reason":"checked"}]
        def transport(host, path, key, body):
            prompt = body["messages"][0]["content"]
            if len(outputs) < 3:
                self.assertIn("Tea shop", prompt)
            if len(outputs) == 1:
                self.assertIn("Thank the waiter", prompt)
            return response(json.dumps(outputs.pop(0)))
        self.assertEqual(list(run(Path(os.environ["RUFLO_PACKAGE"]), Budget(transport))), list(ROLES))
        self.assertFalse(outputs)
