# Offline lesson catalogue audit

The factory runs a deterministic audit before a lesson can enter the media
pipeline. It is implemented in `acl_factory.lesson_audit` and is deliberately
offline: it does not call an LLM, spend provider quota, or publish anything.

The audit checks:

- exactly 1,750 contiguous lesson numbers and unique titles;
- required lesson sections and four-turn dialogue shape;
- non-empty Chinese/English pairs and terminal punctuation;
- context-sensitive pronunciation overrides used by TTS;
- HSK coverage using explicit words and bounded substrings of each phrase.

Docker checks all 1,750 lessons before deployment. At runtime written.take
checks the actual lesson including owner-sealed rows before use and recovery.
Missing or changed text stops the job through the failed-stage notification
path. No model fallback or startup probe is needed. Saved drafts must match
the reconstructed lesson and their binding. The legacy local-audit-v1 trace
indicates technical checks only. No owner or semantic approval is inferred.

The reference is commit d008ba7. catalogue_lock.py stores SHA-256 per lesson
ignoring JSON formatting but retaining key order. Never regenerate it automatically.
Obtain owner permission, review any intentional correction independently in
context, update only its entry via fingerprint(row) and rerun the audit.
Investigate stale drafts separately without clearing them automatically.

The HSK report is informational. Missing HSK words are returned by
`hsk.missing()` for curriculum review; the audit does not invent vocabulary or
silently rewrite lessons to close those gaps.

To run the audit locally:

```bash
PYTHONPATH=src python -m acl_factory.lesson_audit
```

The command prints JSON and exits non-zero if structural or pronunciation
checks fail.
