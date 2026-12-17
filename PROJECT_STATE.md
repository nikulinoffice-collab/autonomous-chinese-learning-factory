# Project state

Updated: 2026-12-17

## Status

Phase 0 baseline implemented. The repository contains a credential-free vertical slice that turns a verified topic into a persisted, reviewable lesson package with script and subtitles. A new binding requirement makes the final production runtime cloud-only and operable from a phone; the owner's computer must not be required.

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
- Ruflo has no configured LLM provider; three Phase 0 agents were registered but execution returned `No LLM provider configured`.
- No YouTube OAuth/client credentials or user authorization.

## Daily release target

The [architecture](docs/ARCHITECTURE.md) and [roadmap](docs/ROADMAP.md) define one 10-minute lesson every day for a US audience. Male voice-over, entertaining scenarios and repeated speaking practice are required. The weekly GitHub demo and Russian sample configuration remain unchanged. No daily production capacity has been demonstrated.

## Next milestone

Validate the three-role Ruflo workflow with a free cloud model before video production. See [audit](docs/RUFLO_AUDIT.md) and [roadmap](docs/ROADMAP.md).

## Binding deployment acceptance criterion

With the owner's computer powered off, a scheduled or phone-triggered job must create and store a video preview, request phone approval, upload an approved video to YouTube as private/unlisted, persist its audit trail, and report success or a recoverable failure.

## Ruflo coordination

Swarm: `swarm-1797526026334-gi00u7` (hierarchical, max 3). Registered agents: architecture reviewer, content-safety reviewer, and QA reviewer. These are audit roles. Production agents are not deployed. Local SQLite round-trip and six mocked routing checks passed. Project configuration, real inference, a budget gateway and cloud recovery tests remain outstanding.

