"""The complete written catalogue is reviewed without network or model calls."""

from acl_factory.lesson_audit import AUDIT_VERSION, catalogue, catalogue_report, review
from acl_factory.readings import read


def test_every_written_lesson_has_a_machine_review():
    report = catalogue_report()
    assert report["version"] == AUDIT_VERSION
    assert report["lessons"] == 1750
    assert report["approved"]
    assert not report["issues"]
    assert all(review(lesson)["approved"] for lesson in catalogue())


def test_contextual_readings_are_applied_after_lexical_segmentation():
    assert read("第三行字")[-2] == "háng"
    assert read("楼下种了很多菜")[2] == "zhòng"
    assert read("李明教他")[2] == "jiāo"
    assert read("还回来")[0] == "huán"


def test_hsk_coverage_does_not_join_adjacent_phrases():
    from acl_factory import hsk

    lessons = [{"words": {}, "talks": [[["晚上，门外", "at night, outside"]]], "examples": []}]
    assert "上门" not in hsk.covered(lessons)
    assert "上门" in hsk.covered([{"talks": [[["上门", "visit"]]]}])
    assert "上门" not in hsk.covered([{"examples": [["晚上", "evening"], ["门外", "outside"]]}])
