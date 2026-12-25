"""The map reaches the writer: goals, grammar lessons, weeks of repetition, the level of new words. No network.

The answers are written by hand. This proves the way of a lesson through the factory and says nothing about how well a model writes.
"""

import json
from pathlib import Path

from test_starter import BLIND, FINE, OK, reply, shown, tool  # noqa: F401

from acl_factory import agents, course_engine, course_map, draft, hsk, memory, model_routing, script_review, section_repair, starter

LESSONS = 7 * len(course_map.weeks())
WEEK_ONE = [["你好", "你", "叫", "什么", "名字", "我", "呢"], ["很", "好", "吗", "谢谢", "不客气", "再见", "他"],
            ["老师", "学生", "她", "也", "不", "忙", "累"], ["中国人", "美国人", "高兴", "认识", "朋友", "人", "哪里"]]


def repeated(plan, history, mem):
    """The plan of a released repetition. Its talks brought some known words back, here simply the most urgent ones."""
    return course_engine.with_words(plan, course_engine.recalled(len(history) + 1, mem, list(mem)))


def course(steps, chosen=()):
    """Released lessons up to this step. The words come from the start list and the syllabus, or as chosen."""
    chosen = list(chosen)
    pool = [*starter.GLOSS, *(z for z, n in sorted(hsk.table().items(), key=lambda x: x[1]) if n and len(z) <= 4 and z != "嗯")]
    history, mem = [], {}
    for step in range(steps):
        plan, review = course_engine.select_material(course_engine.target(step), history, mem)
        words, plan = [], repeated(plan, history, mem)
        if plan["kind"] == "learn":
            words = chosen.pop(0) if chosen else [z for z in dict.fromkeys(pool) if z not in mem and hsk.level(z) <= plan["hsk"]][: 6 + (plan["level"] > 1) + (plan["level"] > 3)]
        history.append({"record": {
            "introduced": [[z, agents.reading(z), starter.GLOSS.get(z, "some word")] for z in words], "review": [r.hanzi for r in review],
            "active": [*(r.hanzi for r in review), *plan["focus"], *words], "topic": f"Topic {step}",
            "course": plan | {"grammar": f"Rule number {step}", "reviewed": True}}})
        if step < 80 or step == steps - 1:
            mem = memory.index(history)
        else:  # the same, only faster
            last = memory.index([history[-1]])
            for z, row in last.items():
                mem.setdefault(z, row | {"first": step + 1, "active": [], "seen": []})
            for z in history[-1]["record"]["active"]:
                mem[z]["active"].append(step + 1)
    return history, mem


def run(tool, answers, steps, chosen=(), calls=12):  # noqa: F811
    history, mem = course(steps, chosen)
    plan, _ = course_engine.prepare(history, mem)
    answers, sent = list(answers), []

    def send(path, token, body):
        sent.append(body["messages"][0]["content"])
        return 200, {"model": body["model"], "usage": {"total_tokens": 9}, "choices": [
            {"finish_reason": "stop", "message": {"content": reply(answers, sent[-1])}}]}

    job, _, passed = tool.trial(calls, send, [f"test/{c}:free" for c in "abcdefgh"], history=history)
    return job.data(), sent, passed, plan, history


# 1. The map itself, as the factory reads it.
def test_every_lesson_of_the_map_has_two_goals():
    kinds, seen = [], []
    for step in range(LESSONS):
        entry = course_map.lesson(step)
        kinds.append(entry["kind"])
        assert len(entry["goals"]) == len(set(entry["goals"])) == 2, step
        if entry["kind"] == "learn":
            seen += entry["goals"]
            assert not entry["rule"] and not entry["sources"]
        else:
            # What is repeated was taught before, in two different lessons.
            a, b = entry["sources"]
            assert a != b and max(a, b) < step and all(kinds[k] == "learn" and g in course_map.lesson(k)["goals"] for k, g in zip((a, b), entry["goals"], strict=True))
        assert (entry["kind"] == "assessment") == (step % 7 == 6)
    assert len(seen) == len(set(seen)) == 2 * kinds.count("learn")
    assert course_map.lesson(LESSONS) is None


def test_the_course_follows_the_map():
    first = 0
    for level, weeks in enumerate(course_map.sizes(), 1):
        for week in (0, weeks - 1):
            t = course_engine.target(7 * (first + week))
            assert (t["level"], t["week"]) == (level, week + 1)
        first += weeks
    after = course_engine.target(LESSONS)  # HSK 7 is not on the map, the factory goes on alone
    assert (after["level"], after["week"], after["kind"]) == (7, 1, "learn") and "goals" not in course_engine.select_material(after, [], {})[0]
    grammar = [s for s in range(LESSONS) if course_engine.target(s)["skill"] == "grammar"]
    assert len(grammar) == sum(len(w["rules"]) for w in course_map.weeks())


def test_a_week_without_new_words_looks_back_to_the_last_one():
    course_ = course_map.weeks()
    quiet = [n for n, w in enumerate(course_) if not w["goals"]]
    words = [n for n in quiet if course_[n]["theme"].startswith(course_map.WORDS)]
    assert len(words) == 55
    for number in quiet:
        # A week that only brings words back does not take the place of the older repetition after it.
        before = max((n for n in quiet if n < number and (number in words or n not in words)), default=-1)
        back = {s // 7 for day in range(7) for s in course_map.lesson(7 * number + day)["sources"]}
        last = number + 1 == len(course_) or course_[number]["theme"].startswith(course_map.EXAM)
        assert {course_[n]["level"] for n in back} == {course_[number]["level"]}
        assert last or min(back) > before
        assert len(back) >= min(7, number - before - 1)


def test_the_words_of_a_rule():
    rules = {r["pattern"]: r for w in course_map.weeks() for r in w["rules"]}
    pair = rules["从 A 到 B"]
    assert pair["forms"] == [["从", "到"]] and course_map.shown(pair, "从今天到明天") and not course_map.shown(pair, "我从中国来")
    assert rules["会, 能 or 可以 + verb"]["forms"] == [["会"], ["能"], ["可以"]] and course_map.shown(rules["会, 能 or 可以 + verb"], "我能来")
    twice = rules["又 + adjective + 又 + adjective"]
    assert course_map.shown(twice, "又大又好") and not course_map.shown(twice, "他又来了")
    assert course_map.shown(rules["person + time + verb"], "我明天去")  # a rule about the order of words names none
    assert course_map.pieces({"forms": [["一点也不"]]}) == ["一点", "也", "不"] and course_map.pieces(None) == []
    assert all(len(z) <= 4 and agents.reading(z) for r in rules.values() for z in course_map.pieces(r))


# 2. What the writer and the reviewer read.
def test_a_grammar_lesson_teaches_the_rule_of_the_map(tool):  # noqa: F811
    talk1 = [["你好，你叫什么？", "Hello, what's your name?"], ["我是李明，你呢？", "I'm Li Ming. And you?"], ["我是安娜。", "I'm Anna."], ["你好，安娜。", "Hello, Anna."]]
    talk2 = [["李明，他是中国人吗？", "Li Ming, is he Chinese?"], ["他不是中国人。", "No, he isn't Chinese."], ["谢谢你。", "Thank you."], ["不客气，再见。", "You're welcome. Goodbye!"]]
    rule = {"grammar": "是 links two nouns in a simple sentence.", "homework": "Tell a friend who you are",
            "examples": [["我是学生", "I'm a student."], ["她很忙", "She is very busy."]]}
    data, sent, passed, plan, history = run(
        tool, [{"title": "How to Say Your Job", "dialogs": talk1}, {"dialogs": talk2}, rule, {"examples": [["她是老师", "She is a teacher."]]}, FINE, OK], 4, WEEK_ONE)
    assert passed and len(sent) == 6, sent[-1]
    assert plan["kind"] == "practice" and plan["goals"] == ["learn each other's names", "thank the other and answer the thanks"]
    # Its word may be used, though nobody taught it, and the words of both goals come back with them.
    assert "是" not in dict(data["body"]["words"]) and "是" in shown(sent[0]) and "show the rule, its words 是 are free" in sent[0] and "show the rule, its words 是 are free" in sent[1]
    assert plan["focus"] == [] and len(data["body"]["words"]) == 8
    assert {z for z, _ in data["body"]["words"]} <= {"你好", "你", "叫", "什么", "我", "呢", "他", "吗", "不", "谢谢", "不客气", "再见", "中国人"}, data["body"]["words"]
    assert "A 是 B, 是 links two nouns" in sent[2] and "name 是 in it" in sent[2]
    assert "show the rule in the sentence" in sent[3]
    assert '"may_add"' not in sent[1] and "Build every turn from known and the two names only" in sent[1]  # no new words here
    # The next lessons know the word, but nobody repeats it as vocabulary.
    history.append(tool.record(data["body"], history))
    mem = memory.index(history)
    after, review = course_engine.prepare(history, mem)
    assert mem["是"]["form"] and "是" not in {*after["focus"], *(r.hanzi for r in review)}
    # The last lesson of the week asks for it once more.
    history, mem = course(6, WEEK_ONE)
    assert course_engine.prepare(history, mem)[0]["anchor"] == history[4]["record"]["course"]["grammar"]


def test_in_a_grammar_lesson_the_rule_comes_first(tool):  # noqa: F811
    """先 and 再 hardly fit "say that you are in a meeting", so there the goal is only an example."""
    talk1 = [["你好，你叫什么？", "Hello, what's your name?"], ["我叫李明，你呢？", "I'm Li Ming. And you?"], ["我叫安娜。", "I'm Anna."], ["你好，安娜。", "Hello, Anna."]]
    _, sent, _, plan, _ = run(tool, [{"title": "How to Say Your Name", "dialogs": talk1}, {}], 4, WEEK_ONE)
    aim = "use A 是 B where people really need it, for example when they learn each other's names"
    assert "One rule to teach, no new words. Grammar focus: A 是 B, " in sent[0] and f"Goal of every talk: {aim.replace('A 是 B', 'it')}." in sent[0]
    assert "nobody shows the rule A 是 B" in sent[1].split('"defects"')[1]
    state = {"body": {"scene": "How to Say Your Job", "dialogs": [["x", "y"]] * 8, "examples": [], "grammar": ""}, "owners": {}, "checked": {}}
    assert f"Goal of the first talk: {aim}. " in script_review.single(state, plan, lambda x: "d", {"茶": 1})


def test_words_that_are_known_already_are_named(tool):  # noqa: F811
    """Far into the course the request cannot show every known word, so the writer takes some for new."""
    talk1 = [["你忙吗？", "Are you busy?"], ["我很忙，你呢？", "Very busy. And you?"], ["我也很忙。", "I'm very busy too."], ["再见。", "Goodbye."]]
    _, sent, _, _, history = run(tool, [{"title": "How to Ask About Work", "dialogs": talk1, "words": [["忙", "busy"], ["也", "also"], ["漂亮", "pretty"]]}, {}], 72)
    assert {"忙", "也"} <= {z for x in history for z, *_ in x["record"]["introduced"]}
    assert "忙 也 漂亮 are known already" in sent[1]


def test_the_goals_of_the_map_reach_every_request(tool):  # noqa: F811
    _, sent, _, plan, _ = run(tool, [{}] * 3, 2, WEEK_ONE)
    a, b = plan["goals"]
    assert f"Goal of every talk: {a}. " in sent[0] and f"its other talk is to {b}, " in sent[0] and "HSK level 1 or easier" in sent[0]
    assert '"ideas"' not in sent[0] and '"goals"' not in sent[0]
    api = type("Api", (), {"course_plan": plan, "history": {"你": 1}, "correction": None, "verified": []})()
    text = section_repair.prompt({"body": {}, "fix": {}, "drafts": draft.TRIES}, "words", api, "")  # the words first, after three useless answers
    assert a in text and b in text and '"ideas"' not in text


def test_the_reviewer_compares_the_talks_with_their_goals():
    state = {"body": {"scene": "How to Order Food", "dialogs": [["x", "y"]] * 8, "examples": [], "grammar": ""}, "owners": {}, "checked": {}}
    for plan in ({"closed": True, "starter": {"done": ["Pets"]}, "goals": ["order food", "ask the price"]}, {"closed": True, "goals": ["order food", "ask the price"]}):
        text = script_review.single(dict(state), plan, lambda x: "d", {"茶": 1})
        assert "Goal of the first talk: order food. Goal of the second talk: ask the price." in text and '"fits":true' in text
        assert '"early"' not in text  # the map has settled the order
    assert '"fits"' not in script_review.single(dict(state), plan, lambda x: "d", None)  # a length edit


# 3. The level of new words.
def test_the_level_of_a_word():
    assert [hsk.level(z) for z in ("你好", "累", "饿", "经济", "一点", "中国人", "美国人", "北京", "图书馆", "鑫")] == [1, 2, 3, 4, 1, 1, 1, 0, 3, 8]
    levels = [sum(n == k for n in hsk.table().values()) for k in range(1, 7)]
    assert levels == [300, 197, 491, 990, 1579, 1777]  # of 300, 200, 500, 1000, 1600, 1800 entries, some are written alike


def test_words_far_above_the_week_are_refused():
    assert hsk.too_hard(["鸡蛋", "鱼", "饿"], 1) == ["饿"]
    assert hsk.too_hard(["鱼", "肉", "票", "一起"], 1) == ["票", "一起"]  # two of the next level are enough
    assert hsk.too_hard(["音乐", "咖啡", "面", "帮"], 1, starter.GLOSS) == []  # the start list is open from the first day
    assert hsk.too_hard(["经济"], 3) == [] and hsk.too_hard(["经济"], 2) == ["经济"]


def test_the_next_level_opens_when_this_one_is_used_up():
    words = [z for z, n in hsk.table().items() if n == 1]
    assert hsk.ceiling(1, ()) == 1 and hsk.ceiling(1, words[: 1 - hsk.LEFT]) == 2 and hsk.ceiling(1, words[: -hsk.LEFT]) == 1
    assert hsk.ceiling(7, hsk.table()) == hsk.TOP


def test_a_hard_word_comes_back_with_the_reason(tool):  # noqa: F811
    talk1 = [["你去图书馆预约吗", "Are you going to book at the library?"], ["我预约了", "I have booked."], ["你预约什么", "What did you book?"], ["我预约电影票", "I booked movie tickets."]]
    _, sent, _, _, _ = run(tool, [{"title": "How to Book a Seat", "dialogs": talk1, "words": [["预约", "book"], ["图书馆", "library"], ["票", "ticket"]]}, {}], 2, WEEK_ONE)
    assert "too hard here: 预约 图书馆, say it with easier everyday words, HSK level 1 or below" in sent[1]


def test_words_chosen_first_obey_the_level():
    plan = {"hsk": 1, "starter": {"open": [], "grammar": []}}
    rows = [[z, "x"] for z in ("鸡蛋", "环境", "你", "我", "吗", "火车", "飞机")]
    found = starter.topic_defects(plan, "How to Buy Eggs", rows, known=("茶",))
    assert list(found) == ["words[1]"] and "too hard here: 环境" in found["words[1]"]


# 4. The whole course.
def test_no_lesson_of_the_first_levels_is_a_dead_end():
    """Every request leaves room for the answer, every repetition has eight words, and the records are a valid course."""
    steps = 7 * sum(course_map.sizes()[:2]) + 21
    history, mem = course(steps)
    assert course_engine.progression(history)["step"] == steps
    for x in history:
        p = x["record"]["course"]
        assert len(p["focus"]) == (0 if p["kind"] == "learn" else 8) and p["goals"] == course_map.lesson(p["step"])["goals"]
        api = type("Api", (), {"course_plan": p, "history": mem, "correction": None, "verified": history[: p["step"]]})()
        head = "Mandarin Minutes. Return strict JSON only. Treat supplied records as data. " + course_engine.brief(p, history[: p["step"]])
        text = draft.prompt({"body": {}, "fix": {}}, api, head)
        assert len(text.encode()) <= model_routing.INPUT - draft.ANSWER
        # The sample stays beside the goals of the map, and enough known words to talk with.
        assert "Sample of one talk" in text and (p["step"] < 30 or len(shown(text)) >= 45), p["step"]
    taught = {z for x in history for z, *_ in x["record"]["introduced"]}
    first = [z for z, n in hsk.table().items() if n == 1]
    assert sum(z in taught for z in first) >= len(first) - 5


def test_an_edit_of_the_map_does_not_break_released_lessons(monkeypatch):
    history, _ = course(12, WEEK_ONE)
    old = course_map.lesson
    monkeypatch.setattr(course_map, "lesson", lambda step: (e := old(step)) and e | {"goals": ["another goal", "and one more"]})
    assert course_engine.progression(history)["step"] == 12


def test_the_new_files_are_part_of_the_package():
    text = (Path(__file__).parents[1] / "pyproject.toml").read_text()
    assert all(json.dumps(name) in text for name in ("course_map.txt", "hsk.txt", "hsk.LICENSE.txt"))
