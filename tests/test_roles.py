import copy
import json
import unittest

from acl_factory.gateway import Denied
from acl_factory.roles import ORDER, REGISTRY, execute


def fixture():
    return {
        "context": {"day":"2026-12-31", "history":["2026-12-30"], "attempt":2,
                    "quota":{"calls":1}, "research":[["Mandarin greetings","https://example.org/a"]],
                    "source":"谢谢"},
        "teacher": {"goal":"Greet and thank", "scene":"Tea shop", "phrases":["你好","谢谢"]},
        "writer": {"turns":[{"cue":"Greet the waiter","pause":4,"answer":"你好"},
                            {"cue":"Thank the waiter","pause":3,"answer":"谢谢"}]},
        "reviewer": {"approved":True, "correction":"xièxie", "reason":"checked"},
    }


class RoleTest(unittest.TestCase):
    def test_individual_roles(self):
        state = fixture()
        expected = {
            "director": ("mode","simulation"),
            "manager": ("previous","2026-12-30"),
            "resources": ("paid_allowed",False),
            "recovery": ("backoff_s",30),
            "research": ("hosts",["example.org"]),
            "strategy": ("basis","search"),
            "teacher": ("phrases",["你好","谢谢"]),
            "pedagogy": ("review_dates",["2027-01-01","2027-01-03","2027-01-07","2027-01-14"]),
            "writer": ("turns",state["writer"]["turns"]),
            "reviewer": ("approved",True),
            "facts": ("evidence","pilot-reference-only"),
            "voice": ("segments",6),
            "visuals": ("frames",6),
            "subtitles": ("cues",4),
            "editor": ("duration_ms",12600),
            "thumbnail": ("text","你好 / 谢谢"),
            "seo": ("tags",["Mandarin","你好","谢谢"]),
            "compliance": ("cleared",False),
            "qa": ("silence_ms",7000),
            "publisher": ("blockers",["simulation","no_video","rights"]),
            "analytics": ("practice_ratio",round(7000/12600,4)),
        }
        self.assertEqual(len(REGISTRY), 21)
        self.assertEqual(ORDER, tuple(expected))
        json.dumps(REGISTRY)
        for role in ORDER:
            with self.subTest(role=role):
                with self.assertRaises(Denied):
                    execute(role,{})
                previous = copy.deepcopy(state)
                result = execute(role,state)
                self.assertEqual(previous,state)
                self.assertEqual(set(result),set(REGISTRY[role]["outputs"]))
                field, value = expected[role]
                actual = result[field]
                if field in {"segments","frames","cues"}:
                    actual = len(actual)
                self.assertEqual(actual,value)
                state[role] = result

    def test_negative_controls(self):
        state = fixture()
        state["context"].update(history=["2026-12-31"], research=[], source="")
        for role in ORDER:
            state[role] = execute(role,state)
        self.assertEqual(state["strategy"]["basis"], "curriculum")
        self.assertIn("duplicate",state["publisher"]["blockers"])
        self.assertFalse(state["publisher"]["publish"])
        for role, key, value in [("reviewer","approved",False), ("reviewer","correction","xiēxie")]:
            with self.assertRaises(Denied):
                execute("qa", {**state,role:{**state[role],key:value}})
        state["editor"]["timeline"][1]["text"] = "你好"
        with self.assertRaisesRegex(Denied,"qa_pause"):
            execute("qa",state)
        state["context"]["quota"] = {"calls": -1}
        with self.assertRaises(Denied):
            execute("resources",state)
        with self.assertRaises(Denied):
            execute("invalid",state)


def test_release_order_matches_pilot():
    from acl_factory.production_team import ORDER as release_order

    assert release_order == ORDER
