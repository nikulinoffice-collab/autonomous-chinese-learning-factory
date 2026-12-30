# STEP 20 readiness — 2026-12-31

Read-only audit and targeted fixes. Both production and publication must stay paused pending launch approval. Do not upload or delete existing YouTube video.

- Actual final PDF (308 pages) SHA-256 d3b6f6a0aa723aee126d18631b5fe2fd10dd0c62bedeb12dd7bf62549ac7a2fc. 105/105 lessons, all 840 Chinese dialogue turns matched by normalized per-lesson fingerprint. Titles and speaking assignments match after typographic apostrophe normalization (100 exact, 5 punctuation-only differences). This does not certify pronunciation, translations or the workbook/audio content.
- Previous CI log: 1822 passed, 3 failed, 2 skipped, 1 xfailed. Actual failures were two lesson-order assertions and missing catalogue_lock.py in the approval version fingerprint, not an apt failure. Corrected these, pending CI. Added test against final PDF evidence.
- Corrected lesson 1 stale narration about being tired and the misleading degree-adverb definition; extended OAuth now rejects incomplete scopes rather than saving a reduced token.
- Daily Aura cap verified in live SQL: 3400. No external generation calls. Shared advert cache not implemented yet; needs persistent private cache with verified PCM and quota reservation semantics.
- STEP 20 database reset remains gated by tests, Edge Function deployment compatibility and verification of existing YouTube video. Preserve snapshots and both pauses.

- STEP 20 reset/undo rehearsed in a rolled-back transaction; then controlled reset committed with both pauses retained. Snapshot edition19 contains two old releases, old lesson-3 draft and checkpoints. Existing YouTube video unchanged.
- Implemented bounded private persistent advert audio cache (five fixed content-addressed keys, valid production lease, integrity checking, no repeated quota reservation on a hit). Cache starts empty; real voices will populate it only during approved production. SQL and Python tests added; full CI remains pending.
