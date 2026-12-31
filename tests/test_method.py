"""Method 2 in the texts of the lessons: fewer new words from HSK 4 on, old words in new sentences, stories in HSK 5 and 6."""

from types import SimpleNamespace

import re
import pytest

from acl_factory import agents, course_engine, course_map, draft, grammar_lab, hsk, readings, starter, story, tale, written

LESSONS = written.lessons()
LATE = {n: x for n, x in LESSONS.items() if course_map.weeks()[(n - 1) // 7]["level"] >= 4}
BACK = {n: x for n, x in LATE.items() if course_map.weeks()[(n - 1) // 7]["theme"].startswith(course_map.WORDS)}
TALES = {n: x for n, x in LATE.items() if course_map.weeks()[(n - 1) // 7]["level"] >= tale.FROM}


def plain(line):
    return agents.join_clauses(line).rstrip("。？！")


@pytest.fixture(scope="module")
def known():
    """The words each lesson may use: those of the lessons before it, its own and the rules of the map."""
    out, words = {}, {"好": "good"}
    for n, x in LESSONS.items():
        for w in course_map.pieces(course_map.lesson(n - 1)["rule"]):
            words.setdefault(w, "")
        rows = [r for t in x["talks"] for r in t] + x["examples"]
        fresh = x.get("words") or x.get("new") or {}
        own = draft.listed_words([list(w) for w in fresh.items()], SimpleNamespace(history=words), [plain(z) for z, _ in rows]) if fresh else {}
        out[n] = (dict(words), own)
        words |= own
        if n not in LATE:  # beginners also keep the words of the starter list they have met
            for z, _ in rows:
                for w in course_map.words(plain(z)):
                    words.setdefault(w, "")
    return out


def test_the_numbers():
    assert len(LESSONS) == 1750 and len(BACK) == 385 and not any("words" in x or "new" in x for x in BACK.values())
    assert len(LATE) == 1428 and len(TALES) == 1127 == sum("questions" in x for x in LESSONS.values()) and TALES.keys() <= LATE.keys()


def test_fewer_new_words_from_hsk_4():
    assert {n: len(x["words"]) for n, x in LATE.items() if "words" in x and len(x["words"]) > 5} == {}


def test_repetitions_from_hsk_4_bring_the_missing_words(known):
    """The words left out of the other lessons (owner's decision, December 25), said in the talks themselves."""
    brought = {n: x["new"] for n, x in LESSONS.items() if "new" in x}
    assert brought.keys() == {n for n, x in LATE.items() if "words" not in x and n not in BACK} and len(brought) == 490
    assert {n: w for n, w in brought.items() if not 2 <= len(w) <= course_engine.BESIDE} == {}
    seen = {}
    for n, x in LESSONS.items():
        for w in x.get("words") or x.get("new") or {}:
            assert seen.setdefault(w, n) == n, (n, seen[w], w)
    for n, new in brought.items():
        words, own = known[n]
        assert own.keys() == new.keys(), n
        said = {w for talk in LESSONS[n]["talks"] for z, _ in talk for w in draft.pieces(plain(z), own, own, words)}
        assert own.keys() <= said, (n, own.keys() - said)
        assert {hsk.level(w) for w in new} <= {4, 5, 6}, n


def test_what_the_course_leaves_out():
    """Official words of HSK 4 to 6 no lesson says. The number may only fall."""
    said = "\n".join(plain(z) for x in LESSONS.values() for z, _ in [r for t in x["talks"] for r in t] + written.extra(x) + x["examples"])
    taught = {w for x in LESSONS.values() for w in x.get("words") or x.get("new") or {}}
    assert len([w for w in hsk.table() if hsk.level(w) in (4, 5, 6) and w not in taught and w not in said]) <= 80


def test_new_sentences_with_old_words(known):
    first = {}
    for n, (_, own) in known.items():
        for w in own:
            first.setdefault(w, n)
    for n, x in LATE.items():
        assert len(x["recall"]) == 3 or n in BACK and 3 <= len(x["recall"]) <= 14, n
        said = {w for z, _ in x["recall"] for w in course_map.words(plain(z))}
        assert sum(first.get(w, n) < n for w in said) >= 3, n


def test_every_word_from_hsk_4_comes_back_three_times(known):
    """The owner chose it on December 25: 385 more lessons, and each word of HSK 4 to 6 is heard in three later lessons."""
    count = {w: 0 for n in LATE for w in known[n][1]}
    for n, x in LATE.items():
        words, own = known[n]
        rows = [r for t in x["talks"] for r in t] + written.extra(x) + x["examples"]
        for w in {w for z, _ in rows for w in draft.pieces(plain(z), own, own, words) or ()} - own.keys():
            if w in count:
                count[w] += 1
    assert {w: k for w, k in count.items() if k < 3} == {}


def test_the_added_sentences_use_known_words(known):
    """The factory checks the words of the talks. These sentences stand outside of them."""
    for n, x in LATE.items():
        words, own = known[n]
        for z, _ in written.extra(x):
            assert draft.pieces(plain(z), own, own, words) is not None, (n, z)
            assert not readings.unclear(plain(z), words.keys(), own.keys()), (n, z)
            assert not {*starter.NAMES} & {*own}, n


def test_no_sentence_twice():
    seen = {}
    for n, x in LESSONS.items():
        for z, _ in [r for t in x["talks"] for r in t] + written.extra(x):
            assert seen.setdefault(plain(z), n) == n, (n, seen[plain(z)], z)


def test_every_sentence_fits_the_screen_and_the_voice():
    for n, x in LATE.items():
        for z, e in [r for t in x["talks"] for r in t] + written.extra(x):
            assert len(plain(z)) <= tale.LINE and agents.english(e, tale.ENGLISH), (n, z)
            assert (z[-1] == "？") == (e[-1] == "?"), (n, z)


def test_the_dialogues_of_hsk_4_are_dialogues():
    for n in LATE.keys() - TALES.keys():
        first, second = ([[plain(z), story.polish(plain(z), e)] for z, e in talk] for talk in LESSONS[n]["talks"])
        assert not any((*map(story.scene, (first, second)), *map(story.unanswered, (first, second)), story.repeated(first, second))), n


def test_the_lines_of_hsk_4_are_short():
    for n in LATE.keys() - TALES.keys():
        assert not [z for talk in LESSONS[n]["talks"] for z, _ in talk if starter.too_long(plain(z), 11)], n


def test_questions_are_questions_in_chinese_too():
    """为什么都 and a surprised question without 吗 are right in a story, so only the added sentences are asked."""
    assert [(n, z) for n, x in LATE.items() for z, e in written.extra(x) if story.unsaid(plain(z), e)] == []


def test_a_story_is_a_story():
    for n, x in TALES.items():
        assert [len(t) for t in x["talks"]] == [4, 4], n
        assert sum(len(plain(z)) for t in x["talks"] for z, _ in t) >= 88, n
        question, answer = x["questions"]
        assert question[0].endswith("？") and not answer[0].endswith("？"), n


def test_not_every_story_ends_with_a_joke():
    """787 of the first 791 stories used to end with an exclamation mark."""
    assert sum(x["talks"][1][-1][0].endswith("！") for x in TALES.values()) < len(TALES) // 20


def test_the_owner_has_read_only_what_did_not_change():
    assert [n for n, x in LESSONS.items() if "read" in x and x["read"] == written.seal(x)] == []  # the text changed after he read it: on December 25, and in the lighter first weeks on December 29
    assert not any("read" in x for n, x in LESSONS.items() if n > 10)


def test_the_wrong_sentence_breaks_one_of_the_examples():
    """The reviewer looks for it among the examples, so it has to be one of them with only the rule broken."""
    for n, x in LESSONS.items():
        if "broken" in x:
            rows, wrong = [plain(z) for z, _ in x["examples"]], plain(x["broken"])
            assert wrong not in rows and any(grammar_lab.variant(wrong, z) for z in rows), n
            assert agents.rule_word(x["grammar"]) == x["point"], n


def test_the_first_week_is_light():
    """The owner, December 29: the first week and the first lesson were too hard. Forty-two new words in a week, twelve in the first lesson."""
    new = {n: len(LESSONS[n].get("words", {})) for n in range(1, 106)}
    assert new[1] <= 9 and max(new[n] for n in range(2, 8)) <= 8 and sum(new[n] for n in range(1, 8)) <= 30
    assert max(sum(new[n] for n in range(w, w + 7)) for w in range(1, 100, 7)) <= 36
    assert all(len(re.sub("[^一-鿿]", "", z)) <= 8 for n in range(1, 8) for talk in LESSONS[n]["talks"] for z, _ in talk)


def test_every_word_of_the_syllabus_is_still_taught_in_hsk_1():
    from acl_factory import hsk

    known = {w for n in range(1, 106) for w in LESSONS[n].get("words", {})}
    # The book lists these five as forms of words the learner knows.
    assert not [w for w, level in hsk.table().items() if level == 1 and not hsk.made(w, known) and w not in {"外", "日", "只", "边", "好玩儿"}]


def test_rare_words_of_hsk_1_come_back_later():
    """Eight words of HSK 1 were hardly ever heard again in the 1645 lessons after it."""
    later = [z for n, x in LESSONS.items() if n > 105 for key in ("talks", "examples", "recall") for z, _ in (sum(x[key], []) if key == "talks" else x.get(key, []))]
    for w in ("中学生", "小学生", "星期日", "女士", "小朋友", "男朋友", "电影院", "这边"):
        assert sum(w in z for z in later) >= 3, w


def test_every_word_of_hsk_2_is_heard_by_the_end_of_hsk_2():
    """The owner, December 31: fifteen words of the syllabus were missing in lessons 1 to 182.
    Four of them are taught without 儿, because the voice reads it as a syllable of its own (repair.straight)."""
    taught = {w for n in range(1, 183) for w in LESSONS[n].get("words", {})}
    said = "\n".join(plain(z) for n in range(1, 183) for talk in LESSONS[n]["talks"] for z, _ in talk)
    asked = "万 下来 回来 奶茶 眼睛 考 考试 足球 送 那样 门票".split()
    assert [w for w in (*asked, "一会", "女孩", "男孩", "小孩") if w not in taught or w not in said] == []
