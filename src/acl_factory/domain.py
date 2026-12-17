from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from enum import StrEnum
from hashlib import sha256
import json


class JobStatus(StrEnum):
    PLANNED = "planned"
    RUNNING = "running"
    NEEDS_APPROVAL = "needs_approval"
    APPROVED = "approved"
    FAILED = "failed"


@dataclass(frozen=True)
class LessonSpec:
    topic: str
    level: str = "HSK1"
    explanation_language: str = "ru"

    @property
    def job_id(self) -> str:
        canonical = json.dumps(asdict(self), ensure_ascii=False, sort_keys=True)
        return sha256(canonical.encode()).hexdigest()[:16]


@dataclass(frozen=True)
class LessonPackage:
    job_id: str
    title: str
    hanzi: str
    pinyin: str
    translation: str
    script: str
    created_at: str

    @classmethod
    def create(cls, spec: LessonSpec, content: dict[str, str]) -> "LessonPackage":
        return cls(
            job_id=spec.job_id,
            title=content["title"],
            hanzi=content["hanzi"],
            pinyin=content["pinyin"],
            translation=content["translation"],
            script=content["script"],
            created_at=datetime.now(UTC).isoformat(),
        )

