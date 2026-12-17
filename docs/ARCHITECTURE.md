# Architecture

The system is a stateful pipeline, not an unrestricted autonomous publisher. Production is cloud-only and must not depend on the owner's computer being powered on.

```text
Topic intake -> lesson research -> fact/pinyin checks -> script
  -> media providers -> composition -> technical QA -> human approval
  -> YouTube adapter -> analytics -> feedback into planning
                         |
                    SQLite job ledger
```

For deployment, the local ledger evolves into a hosted durable database/queue. GitHub Actions is the first worker/orchestrator; object storage holds large media; a phone browser or authenticated bot exposes only bounded operations such as start, approve, retry, pause, and stop.

## Boundaries

- `domain`: immutable lesson/job records and explicit lifecycle states.
- `providers`: swappable writer, research, TTS, image, music, render, and publishing interfaces.
- `pipeline`: idempotent orchestration, artifact binding, retries, and approval gates.
- `store`: durable job ledger, attempts, errors, provenance, and recovery.
- future `quality`: Hanzi/pinyin alignment, claim citations, audio/subtitle timing, rights metadata.
- future `youtube`: OAuth, resumable upload, metadata, scheduled publication, analytics; disabled by default.

## Safety invariants

Publishing requires explicit approval. Every asset must carry source, license, checksum, and generation metadata. A failed stage persists its error and may be retried without duplicating completed work. Secrets are environment variables or an OS secret store and never enter artifacts or Git.

No production component may require a callback to localhost, a home-network port, a self-hosted runner, or files stored only on the owner's computer. Initial OAuth may be completed in a phone browser; subsequent operation uses a securely stored refresh token.

## Initial data model

`jobs(id, status, payload, error, attempts, updated_at)` is implemented. Later migrations add `assets`, `claims`, `approvals`, `provider_runs`, and `publications` with foreign keys and immutable audit events.

