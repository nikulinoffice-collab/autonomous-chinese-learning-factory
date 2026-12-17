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
- Local Ruflo audit agents lacked credentials. The separate GitHub team uses scoped environment secrets.
- No YouTube OAuth/client credentials or user authorization.

## Daily release target

The [architecture](docs/ARCHITECTURE.md) and [roadmap](docs/ROADMAP.md) define one 10-minute lesson every day for a US audience. Male voice-over, entertaining scenarios and repeated speaking practice are required. The weekly GitHub demo and Russian sample configuration remain unchanged. No daily production capacity has been demonstrated.

## Next milestone

Extend the [tested cloud team](docs/TEAM.md) to a full lesson, persistent recovery, quota reconciliation and more linguistic checks. No full episode generated yet.

## Binding deployment acceptance criterion

Production must run without the owner's computer, Codex installation, session, subscription, local MCP or daily phone input. The cloud scheduler must initiate seven consecutive daily cycles and recover on a clean worker from cloud state. Verify in simulation before separately authorized autonomous publishing.

Current evidence covers a manually triggered cloud exercise only. The team workflow still uses workflow_dispatch. Persistent recovery, an autonomous scheduler and unattended publication remain unverified.

### Supervised pilot

With the owner's computer powered off, a scheduled or phone-triggered job must create and store a video preview, request phone approval, upload an approved video to YouTube as private/unlisted, persist its audit trail, and report success or a recoverable failure.

## Ruflo coordination

Swarm: `swarm-1797526026334-gi00u7` (hierarchical, max 3). Registered agents: architecture reviewer, content-safety reviewer, and QA reviewer. These are audit roles. The separate cloud workflow creates a fresh three-role swarm per run. Live validation passed on run 50138839883 with Groq fallback and Cloudflare review. Durable recovery remains open.

