from __future__ import annotations

from dataclasses import asdict
import json
from pathlib import Path

from .domain import JobStatus, LessonPackage, LessonSpec
from .providers import LessonWriter
from .store import JobStore


class ProductionPipeline:
    def __init__(self, store: JobStore, writer: LessonWriter, artifact_root: Path) -> None:
        self.store = store
        self.writer = writer
        self.artifact_root = artifact_root

    def run(self, spec: LessonSpec, force: bool = False) -> LessonPackage:
        existing = self.store.get(spec.job_id)
        if existing and existing["status"] == JobStatus.NEEDS_APPROVAL and not force:
            return LessonPackage(**json.loads(existing["payload"]))
        self.store.start(spec.job_id)
        try:
            package = LessonPackage.create(spec, self.writer.write(spec))
            self._write_artifacts(package)
            self.store.complete(package)
            return package
        except Exception as exc:
            self.store.fail(spec.job_id, str(exc))
            raise

    def _write_artifacts(self, package: LessonPackage) -> None:
        target = self.artifact_root / package.job_id
        target.mkdir(parents=True, exist_ok=True)
        (target / "lesson.json").write_text(
            json.dumps(asdict(package), ensure_ascii=False, indent=2), encoding="utf-8"
        )
        (target / "script.txt").write_text(package.script + "\n", encoding="utf-8")
        (target / "captions.srt").write_text(
            f"1\n00:00:00,000 --> 00:00:08,000\n{package.hanzi} — {package.pinyin}\n\n"
            f"2\n00:00:08,000 --> 00:00:16,000\n{package.translation}\n",
            encoding="utf-8",
        )

