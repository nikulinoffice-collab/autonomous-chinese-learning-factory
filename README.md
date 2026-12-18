# Autonomous Chinese Learning AI Factory

[Neural narration](VOICES.md) — English Michael and Mandarin Yunxi, pre-rendered for the 30-lesson course.

[Autonomous cloud setup](AUTONOMOUS.md) · Daily private review packages on Render and Supabase. Deployment requires separate free accounts.

[Video studio and supervised delivery](STUDIO.md) — standalone 30-lesson renderer. Existing team integration remains a separate smoke test.
**[Архитектура](docs/ARCHITECTURE.md) · [Дорожная карта](docs/ROADMAP.md) · [Статус](PROJECT_STATE.md)**

Production target — one 10-minute Mandarin lesson every day for US beginners, with male voice-over, playful situations and extensive speaking practice. The weekly workflow still generates Russian demo materials only. It does not publish to YouTube.

Local demo mode creates scripts and sample subtitles without credentials. The separate cloud integration runs a two-turn Mandarin drill with persistent recovery.

The cloud-only production target is described in [cloud and phone operation](docs/CLOUD_PHONE_OPERATION.md).

[Cloud Ruflo team](docs/TEAM.md) — 21 registered roles, three model-backed agents, encrypted SQLite checkpoints, daily integration slots and a phone-readable usage report. No video rendering or publication.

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
