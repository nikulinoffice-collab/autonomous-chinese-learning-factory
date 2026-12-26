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

`script_qa.preflight()` refuses to start media work if the catalogue audit is
not approved. `written.take()` uses the same audit for lessons without an owner
seal and records `local-audit-v1` in the review trace. An owner seal remains
valid and is preserved for backward compatibility.

The HSK report is informational. Missing HSK words are returned by
`hsk.missing()` for curriculum review; the audit does not invent vocabulary or
silently rewrite lessons to close those gaps.

To run the audit locally:

```bash
PYTHONPATH=src python -m acl_factory.lesson_audit
```

The command prints JSON and exits non-zero if structural or pronunciation
checks fail.
