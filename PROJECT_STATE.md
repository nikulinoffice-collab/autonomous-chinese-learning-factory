# Project state

Updated: 2026-12-17

## Status

Phase 0 baseline implemented. The repository contains a credential-free vertical slice that turns a verified topic into a persisted, reviewable lesson package with script and subtitles.

## Verified capabilities

- deterministic HSK1 lessons for `приветствие` and `спасибо`;
- stable job IDs, idempotent reruns, retry attempt tracking, and persisted failures;
- SQLite lifecycle state;
- UTF-8 JSON/script/SRT artifacts;
- mandatory `needs_approval` state; no autonomous upload path;
- automated tests for success, idempotency, and failure recovery state.

## Environment blockers

- FFmpeg, Docker, and Ollama unavailable.
- Ruflo has no configured LLM provider; three Phase 0 agents were registered but execution returned `No LLM provider configured`.
- No YouTube OAuth/client credentials or user authorization.

## Next actions

1. Add schema migrations and provenance/approval/audit-event tables.
2. Implement configuration and provider registry with budgets and circuit breakers.
3. Install FFmpeg and add a deterministic slideshow renderer.
4. Add pinyin/Hanzi validation and cited claim records.
5. Configure one Ruflo LLM provider, then run architecture/content/QA agent reviews.
6. Add YouTube integration only after OAuth authorization and policy review.

## Ruflo coordination

Swarm: `swarm-1797526026334-gi00u7` (hierarchical, max 3). Registered agents: architecture reviewer, content-safety reviewer, and QA reviewer. Their execution is blocked only by missing provider credentials.

