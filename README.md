# Autonomous Chinese Learning AI Factory

**[Архитектура](docs/ARCHITECTURE.md) · [Дорожная карта](docs/ROADMAP.md) · [Статус](PROJECT_STATE.md)**

Production target — one 10-minute Mandarin lesson every day for US beginners, with male voice-over, playful situations and extensive speaking practice. The weekly workflow still generates Russian demo materials only. It does not publish to YouTube.

Free-first production pipeline for accurate Chinese-learning educational videos. The current MVP is deliberately offline: it creates a verified lesson package, script, subtitles, and durable SQLite job state without credentials or paid services.

The production target is cloud-only: the owner's computer may remain switched off. Scheduled jobs, rendering, storage, approval, and YouTube upload run on hosted services; the owner operates them from a phone when intervention is needed. See [cloud and phone operation](docs/CLOUD_PHONE_OPERATION.md).

[Cloud Ruflo team](docs/TEAM.md) — a manual three-agent Mandarin exercise with bounded model calls and independent review. This run does not publish video.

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

