# STEP 22 — organic growth, increment 1

Production and release retain their existing priority, course, style and zero-cost provider budgets.
New optional tasks run only after the release operation, behind the existing publisher fence; failures do not set publisher failure.
- Notification flag enabled for new uploads only. Existing scheduled videos are not reuploaded.
- Six HSK playlists, created lazily when the first public video of each level exists: reconcile owned public lists by exact title and check membership before insert.
- Public-only navigation refreshes when neighbors publish; owner text, title, book block and existing metadata remain intact.
- Per-video observations at 24/72/168/336/720 hours (latest due milestone, actual observation time, not reconstructed historical counters). Reporting data can lag. Unknown is not zero.
- Reach Reporting API job is discovered or created, newest available daily CSV is downloaded via allowlisted hosts and bounded; historical backfill ingestion is not implemented. No assumed availability before live verification.
- Optional traffic source and retention query with sufficient views. Heuristic diagnoses only, no automatic title/cover edits. No new TTS, no paid calls.
- Reconciled the existing live step22_bounded_growth migration with the GitHub implementation rather than replacing its private schema. Private task receipts, RLS/revocations, lease check, cooldown, bounded data; detailed observations and reach rows expire after 29 days via retention job. No public raw data exposure.
- Follow-up scope not yet implemented: competitor evidence, thumbnail scoring, Shorts re-layout and QC, publication-time optimization, reversible metadata adaptation,  The existing analytics panel shows live growth receipts and native metrics. Do not equate this increment with complete STEP 22 or guaranteed impressions.

Official API references: https://developers.google.com/youtube/reporting/v1/reports/channel_reports and https://developers.google.com/youtube/analytics/channel_reports and https://developers.google.com/youtube/data/reference/rest/v3/playlistItems/insert.

Hardening: at most one navigation mutation per distribution tick, 35-second optional deadline, recheck both neighboring videos before linking, exact managed-link matching to preserve owner notes, Pacific timezone for reach reports. The native CTR field is displayed without assuming a unit conversion.

The existing weekly Telegram event includes a bounded native growth digest when the owner's weekly reports are enabled. /growth and /analytics are read-only aliases, /retention shows available native retention observations. Metrics task uses the latest actual reach row from the last 7 days; no invented reach, no duplicated raw reach retention clock.
