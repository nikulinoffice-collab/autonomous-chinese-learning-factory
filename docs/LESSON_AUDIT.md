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

## Optional course diagnostics

With the studio dependencies installed, run from the project root:

```bash
PYTHONPATH=src python tools/course_diagnostics.py > report.json
```

This offline report is not a publish gate. It checks the source catalogue and
constructs the Google phoneme instructions without submitting them. It compares
the tone numbers to the display colors. Both use the same tone rules, so an
agreement does not establish correct pronunciation. No audio is measured.
A clause_context flag means that splitting at punctuation changes a reading.
A third_group flag identifies runs of three or more third tones for contextual
review. Neither is by itself proof of a defect.

For each entry of the local HSK 1–6 list, taught is the first explicit words/new
lesson, seen is the first literal match within an uninterrupted string of Han
characters, and token is the first separate match from readings.cut. The latter
is an estimate. Repeats counts distinct later lessons with such a match, not
exposures within a lesson. The curriculum test in test_method uses another
segmentation based on words already taught. The report uses only talks,
examples, recall and questions for phrase matches. No synonym expansion.
Edges compare the last and first seven lessons around each level boundary.
Lengths count characters in the eight core sentences, not audio duration.
