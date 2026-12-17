# Autonomous Chinese Learning AI Factory

Free-first production pipeline for accurate Chinese-learning educational videos. The current MVP is deliberately offline: it creates a verified lesson package, script, subtitles, and durable SQLite job state without credentials or paid services.

## Quick start

```powershell
$env:PYTHONPATH = "src"
python -m acl_factory.cli приветствие
python -m pytest
```

Generated packages remain in `needs_approval`; publishing is intentionally impossible until a human approves the factual, pedagogical, licensing, and platform-policy checks.

## Current scope

- deterministic, verified HSK1 sample provider;
- idempotent and retryable job execution;
- SQLite state that survives restart;
- JSON, text script, and SRT artifacts;
- provider boundary ready for LLM/TTS/rendering adapters;
- no mandatory paid dependency.

See [architecture](docs/ARCHITECTURE.md), [roadmap](docs/ROADMAP.md), [environment audit](docs/ENVIRONMENT_AUDIT.md), and [project state](PROJECT_STATE.md).

