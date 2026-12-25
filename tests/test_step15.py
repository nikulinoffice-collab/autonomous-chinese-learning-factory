from dataclasses import replace
import pytest
from acl_factory import course_engine as ce, agents
from acl_factory.agents import reading
from acl_factory.lesson_v2 import lesson_script
from acl_factory.directed import estimate
from acl_factory.curriculum import Phrase
from acl_factory.memory import index
from acl_factory.script_qa import audit


def test_decade():
    history = []
    mem = {}
    goals = set()
    levels = set()
    for step in range(3650):
        n = step + 1
        p, review = ce.select_material(ce.target(step), history, mem)
        # The talks of a repetition bring its words back, here the most urgent ones that the warm-up left.
        warmup = {x.hanzi for x in review}
        p = ce.with_words(p, ce.recalled(n, mem, [z for z in mem if z not in warmup]))
        assert p["goal"] not in goals
        goals.add(p["goal"])
        levels.add(p["level"])
        assert p["requires"] == (step - 1 if step else None)
        active = [x.hanzi for x in review] + p["focus"]
        assert len(active) == len(set(active))
        assert not (set(active) - mem.keys())
        for z in active:
            mem[z]["active"].append(n)
            mem[z]["seen"].append(n)
        fresh = []
        if p["kind"] == "learn":
            for i in range(8):
                z = str(n * 10 + i)
                fresh.append([z, "x", "X"])
                mem[z] = dict(phrase=Phrase(z, "x", "X"), active=[], seen=[], first=n)
        for z in ce.course_map.pieces(p.get("rule")):
            mem.setdefault(z, dict(phrase=Phrase(z, reading(z), "word of a rule"), active=[], seen=[], first=n, form=True))
        history.append(
            dict(
                record=dict(
                    course=dict(p, grammar="X", reviewed=True),
                    introduced=fresh,
                    review=active,
                    active=active,
                )
            )
        )
    assert len(levels) == 9 and p["continuing"]
    assert ce.progression(history) == ce.target(3650)
    assert index(history) == mem
    # A repetition may bring up to four new words, none of them known before.
    record = history[5]["record"]
    old = record["course"]["focus"], record["active"]
    for fresh, fits in ((["新", "旧"], True), (list("甲乙丙丁戊"), False), ([history[0]["record"]["introduced"][0][0]], False)):
        kept = [z for z in old[0] if z not in fresh][len(fresh) :]
        record["introduced"], record["course"]["focus"] = [[z, "x", "X"] for z in fresh], [*fresh, *kept]
        record["active"] = [z for z in old[1] if z not in fresh]
        if fits:
            assert ce.progression(history) == ce.target(3650) and {*fresh} <= index(history).keys()
        else:
            with pytest.raises(ValueError):
                ce.progression(history)
    record["introduced"], record["course"]["focus"], record["active"] = [], *old
    unseen = sum(not r["active"] for r in mem.values() if not r.get("form"))  # words of a rule are no vocabulary
    print(len(mem), unseen, sum(len(r["active"]) for r in mem.values()))
    assert unseen < 30
    history[5]["record"]["active"] = []
    with pytest.raises(ValueError):
        ce.progression(history)


@pytest.mark.parametrize("step", [0, 5, 6, 3650])
def test_sections(markers, step):
    p = ce.target(step)
    p.update(
        focus=[] if p["kind"] == "learn" else [x.hanzi for x in markers.words],
        meanings={},
    )
    review = tuple(Phrase(str(i), "x", "X") for i in range(7))
    u = replace(markers, plan=p, scene="Marker Alpha", review=review)
    blocks = lesson_script(step + 2, u)
    estimate(blocks)
    assert len(audit(step + 2, blocks, u)["review"]) == 7
    assert ce.evidence(u, p)["upcoming"]["skill"] == ce.target(step + 1)["skill"]
    assert ce.evidence(u, p)["upcoming"].get("goals") == (ce.course_map.lesson(step + 1) or {}).get("goals")


def test_gates(markers):
    p, _ = ce.prepare([], {})
    u = replace(markers, plan=p, scene="Marker Alpha")
    ce.check(u, p, [])
    with pytest.raises(ValueError, match="scene"):
        ce.check(u, p, [dict(record=dict(topic="The Alpha Markers"))])
    with pytest.raises(ValueError, match="dialogue"):
        ce.check(u, p, [dict(record=dict(topic="Beta", course=ce.evidence(u, p)))])
    with pytest.raises(ValueError):
        ce.progression([dict(record=dict(course=ce.target(1)))])
    assert agents.normalize_hanzi(" 一。 ", 1, 1) == "一"
    for x in ["一1", "一 一", "一。二", [], None, ""]:
        with pytest.raises(ValueError):
            agents.normalize_hanzi(x, 1, 4)


@pytest.mark.parametrize("step,count,new", [(0, 6, 0), (1, 7, 0), (4, 8, 0), (5, 8, 0), (6, 8, 0), (5, 6, 4)])
def test_course_clock(step, count, new, tmp_path, markers):
    from acl_factory.directed import fit, key
    from acl_factory.script_qa import evidence

    p = ce.target(step)
    p.update(focus=[] if p["kind"] == "learn" else [x.hanzi for x in markers.words[:count]], meanings={})
    if new:
        p["closed"], p["new"] = True, p["focus"][:new]  # each is said in a line of the talk
        said = tuple(replace(d, hanzi=w.hanzi + d.hanzi, pinyin="x x") for w, d in zip(markers.words, markers.scenes[0]))
        markers = replace(markers, scenes=(said, markers.scenes[1]))
    review = tuple(Phrase(str(i), "x", "X") for i in range(7 if step else 2))
    u = replace(
        markers,
        plan=p,
        words=markers.words[:count],
        scene="Marker Alpha",
        review=review,
    )
    blocks = lesson_script(step + 2, u)
    for block in blocks:
        for line in block:
            with (tmp_path / key(line)).open("wb") as f:
                f.truncate(96000)
    report = evidence(step + 2, fit(blocks, step + 2, tmp_path), u)
    assert report["seconds"] == 600
    assert len(report["introduced"]) == (count if p["kind"] == "learn" else new)
    assert set(report["active"]) == set(p["focus"][new:] + [x.hanzi for x in review])
