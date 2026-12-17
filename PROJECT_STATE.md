# Project state

Updated: 2026-12-17

## Status

Cloud A/B integration tested on a two-turn drill. See [runbook and evidence](docs/TEAM.md). Production is not enabled.

## Verified capabilities

- deterministic HSK1 lessons for `приветствие` and `спасибо`;
- stable job IDs, idempotent reruns, retry attempt tracking, and persisted failures;
- SQLite lifecycle state;
- UTF-8 JSON/script/SRT artifacts;
- mandatory `needs_approval` state; no autonomous upload path;
- automated tests for success, idempotency, and failure recovery state.
- GitHub Actions cloud workflow for scheduled or phone-triggered test and review-package generation.

## Environment blockers

- FFmpeg, Docker, and Ollama unavailable.
- Local Ruflo audit agents lacked credentials. The separate GitHub team uses scoped environment secrets.
- No YouTube OAuth/client credentials or user authorization.

## Daily release target

The [architecture](docs/ARCHITECTURE.md) and [roadmap](docs/ROADMAP.md) define one 10-minute lesson every day for a US audience. Male voice-over, entertaining scenarios and repeated speaking practice are required. The weekly GitHub demo and Russian sample configuration remain unchanged. No daily production capacity has been demonstrated.

## Next milestone

Observe scheduled cycles and migrate beyond the two-turn pilot to the curriculum and full scripts. Cloud billing balances and long-duration reliability are not verified.

## Binding deployment acceptance criterion

Production must run without the owner's computer, Codex installation, session, subscription, local MCP or daily phone input. The cloud scheduler must initiate seven consecutive daily cycles and recover on a clean worker from cloud state. Verify in simulation before separately authorized autonomous publishing.

The team workflow supports cron and manual runs. Recovery and retries were verified on separate manually started GitHub workers. Seven scheduled unattended days have not been verified.

### Supervised pilot

With the owner's computer powered off, a scheduled or phone-triggered job must create and store a video preview, request phone approval, upload an approved video to YouTube as private/unlisted, persist its audit trail, and report success or a recoverable failure.

## Ruflo coordination

The initial local audit swarm is separate. Each cloud run registers 21 roles with pinned Ruflo 3.88.0. Python handles 18 deterministic roles. The other three use model calls. The queue, usage ledger and checkpoints share an encrypted SQLite snapshot on factory-state.

