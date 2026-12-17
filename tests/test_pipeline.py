from pathlib import Path

import pytest

from acl_factory.domain import JobStatus, LessonSpec
from acl_factory.pipeline import ProductionPipeline
from acl_factory.providers import DeterministicLessonWriter
from acl_factory.store import JobStore


def make_pipeline(tmp_path: Path) -> ProductionPipeline:
    return ProductionPipeline(
        JobStore(tmp_path / "data" / "factory.db"),
        DeterministicLessonWriter(),
        tmp_path / "artifacts",
    )


def test_offline_pipeline_creates_reviewable_package(tmp_path: Path) -> None:
    pipeline = make_pipeline(tmp_path)
    spec = LessonSpec("приветствие")
    package = pipeline.run(spec)
    assert package.hanzi == "你好"
    assert package.pinyin == "nǐ hǎo"
    assert (tmp_path / "artifacts" / spec.job_id / "lesson.json").exists()
    assert (tmp_path / "artifacts" / spec.job_id / "captions.srt").exists()
    assert pipeline.store.get(spec.job_id)["status"] == JobStatus.NEEDS_APPROVAL


def test_pipeline_is_idempotent(tmp_path: Path) -> None:
    pipeline = make_pipeline(tmp_path)
    spec = LessonSpec("спасибо")
    first = pipeline.run(spec)
    second = pipeline.run(spec)
    assert first == second
    assert pipeline.store.get(spec.job_id)["attempts"] == 1


def test_failure_is_persisted(tmp_path: Path) -> None:
    pipeline = make_pipeline(tmp_path)
    spec = LessonSpec("неизвестная тема")
    with pytest.raises(ValueError):
        pipeline.run(spec)
    row = pipeline.store.get(spec.job_id)
    assert row["status"] == JobStatus.FAILED
    assert "no verified lesson" in row["error"]

