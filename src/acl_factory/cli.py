from __future__ import annotations

import argparse
import json
from pathlib import Path

from .domain import LessonSpec
from .pipeline import ProductionPipeline
from .providers import DeterministicLessonWriter
from .store import JobStore


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Chinese-learning content factory")
    parser.add_argument("topic", help="Verified offline topic, e.g. приветствие or спасибо")
    parser.add_argument("--level", default="HSK1")
    parser.add_argument("--data-dir", type=Path, default=Path("data"))
    parser.add_argument("--artifacts", type=Path, default=Path("artifacts"))
    parser.add_argument("--force", action="store_true")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    pipeline = ProductionPipeline(
        JobStore(args.data_dir / "factory.db"),
        DeterministicLessonWriter(),
        args.artifacts,
    )
    package = pipeline.run(LessonSpec(topic=args.topic, level=args.level), force=args.force)
    print(json.dumps(package.__dict__, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

