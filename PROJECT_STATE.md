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

Build a private pilot MP4 with US English instruction and Mandarin practice. Verify voice rights, timing, subtitles and response pauses on a phone. Measure resource consumption before selecting production services. Follow roadmap stages 3–8 for rollout.

## Binding deployment acceptance criterion

With the owner's computer powered off, a scheduled or phone-triggered job must create and store a video preview, request phone approval, upload an approved video to YouTube as private/unlisted, persist its audit trail, and report success or a recoverable failure.

## Ruflo coordination

Swarm: `swarm-1797526026334-gi00u7` (hierarchical, max 3). Registered agents: architecture reviewer, content-safety reviewer, and QA reviewer. Their execution is blocked only by missing provider credentials.

