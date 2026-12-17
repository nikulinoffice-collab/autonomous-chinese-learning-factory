# Cloud-only operation from a phone

The final factory must work with both personal devices switched off and without any Codex runtime, session or subscription. Cloud scheduling, credentials, instructions and recovery must be independent of developer tools. Autonomous mode requires separate authorization. After activation, scheduled releases that pass all checks require no phone interaction. The [Ruflo integration](TEAM.md) supports scheduled checks and manual controls. The following preview and publication controls are targets for later stages.

The [daily roadmap](ROADMAP.md) supersedes earlier deployment proposals. Production targets one 10-minute video per day. The current weekly demo implements only steps 1–2 and review package download. The remaining controls and services below are planned.

## Mandatory production invariant

The final factory must continue working while the owner's computer is switched off. Production jobs run only on hosted infrastructure. A phone is the operator console for setup, approval, monitoring, retry, pause, and emergency stop; it is not used for rendering.

## Target topology

```text
Phone browser / optional Telegram bot
        -> authenticated control API
        -> durable queue and job database
        -> hosted CPU render worker (FFmpeg)
        -> object storage
        -> quality checks + phone approval in supervised mode
        -> YouTube resumable upload
```

GitHub Actions runs tests and generates demonstration packages. Production rendering infrastructure will be selected after measuring the pilot and verifying permitted use and zero-cost limits.

## Free-first service choices

- GitHub Actions: orchestration and temporary Linux render workers. Standard GitHub-hosted runners are free for public repositories; private repositories consume the account's included minutes.
- Cloudflare R2 Standard: optional durable video/artifact storage. Its published free allowance is 10 GB-month, 1 million Class A operations, 10 million Class B operations, and free egress. Account setup may still require enabling an R2 subscription.
- YouTube Data API: resumable uploads using the narrow `youtube.upload` OAuth scope and a refresh token kept only in encrypted secrets.
- GitHub encrypted secrets initially; a dedicated cloud secret manager becomes preferable if the control plane moves beyond Actions.

Free tiers are budgets, not guarantees. The scheduler must stop before a limit, retain a manual retry path, and never silently incur paid usage.

## Phone workflow

1. Open the repository's Actions page in a phone browser.
2. Run **Cloud video factory**, enter the topic and level, or let the weekly schedule run.
3. Review the generated package and later the rendered preview.
4. Approve a separate publish job. Publishing defaults to `private` or `unlisted`, never directly to `public`.
5. Inspect the resulting YouTube URL and job audit log; retry or stop from the same phone interface.

## One-time setup

The operator must create/choose a GitHub repository, enable Actions, and add required secrets. YouTube requires an initial OAuth authorization. Google documents that refresh tokens allow later access-token renewal without repeated prompts, but tokens can expire or be revoked; the phone UI therefore needs a reauthorization alert and recovery path.

## Required secrets (future upload stage)

- `YOUTUBE_CLIENT_ID`
- `YOUTUBE_CLIENT_SECRET`
- `YOUTUBE_REFRESH_TOKEN`
- optional R2 account, access-key, secret-key, and bucket values
- one control-plane authentication secret if a Telegram/web control surface is enabled

Secrets must never be embedded in videos, artifacts, logs, repository files, or mobile notifications.

