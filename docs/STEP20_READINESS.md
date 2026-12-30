# STEP 20 readiness — 2026-12-31

Read-only audit and targeted fixes. Both production and publication must stay paused pending launch approval. Do not upload or delete existing YouTube video.

- Actual final PDF (308 pages) SHA-256 d3b6f6a0aa723aee126d18631b5fe2fd10dd0c62bedeb12dd7bf62549ac7a2fc. 105/105 lessons, all 840 Chinese dialogue turns matched by normalized per-lesson fingerprint. Titles and speaking assignments match after typographic apostrophe normalization (100 exact, 5 punctuation-only differences). This does not certify pronunciation, translations or the workbook/audio content.
- Previous CI log: 1822 passed, 3 failed, 2 skipped, 1 xfailed. Actual failures were two lesson-order assertions and missing catalogue_lock.py in the approval version fingerprint, not an apt failure. Corrected these, pending CI. Added test against final PDF evidence.
- Corrected lesson 1 stale narration about being tired and the misleading degree-adverb definition; extended OAuth now rejects incomplete scopes rather than saving a reduced token.
- Daily Aura cap verified in live SQL: 3400. No external generation calls. Shared advert cache not implemented yet; needs persistent private cache with verified PCM and quota reservation semantics.
- STEP 20 database reset remains gated by tests, Edge Function deployment compatibility and verification of existing YouTube video. Preserve snapshots and both pauses.

- STEP 20 reset/undo rehearsed in a rolled-back transaction; then controlled reset committed with both pauses retained. Snapshot edition19 contains two old releases, old lesson-3 draft and checkpoints. Existing YouTube video unchanged.
- Implemented bounded private persistent advert audio cache (five fixed content-addressed keys, valid production lease, integrity checking, no repeated quota reservation on a hit). Cache starts empty; real voices will populate it only during approved production. SQL and Python tests added; full CI remains pending.

## Final PDF recheck and remaining gates (31 December)

- Re-extracted all 105 lesson pages from the re-uploaded final PDF. Independently computed SHA-256 of canonical Chinese dialogue/example/headword sets plus English title and speaking task D, and compared it with the actual locked catalogue. Exact normalized match: 105 lessons, 840 dialogue turns, 210 grammar examples, 354 daily vocabulary entries (including extra words and excluding review days). Canonical digest: df5134b875e5668e0dca3b97f5bcaa9ef7a854c1a081c5c3047e6d72048c05c9. The five earlier apostrophe differences are typography; the earlier apparent example/vocabulary differences were extraction artifacts. Added independent digest regression tests. No book content or catalogue rewritten.
- Four deployed Edge Functions checked: lesson-store recognizes step20, Telegram archive path recognizes step20, preview and quota match repository after replacing only deployment digests. Retire-archive intentionally remains disabled.
- Book description normalization is idempotent, removes old Payhip links and duplicate Eduteca lines even on restored descriptions; no book link outside HSK 1. External store and old YouTube video availability could not be confirmed. No upload or publication attempted.
- Live state: step20, paused production and publisher, no active new release, old snapshot preserved; owner OAuth edit scope still false. Last complete general CI had failures; new runs remain queued. Do not declare full PASS or start production until latest CI and owner-side gates are verified. No paid service enabled.

## Acceptance follow-up

- Run 52862886827 general checks: 1841 passed, 5 failed, 2 skipped, 1 xfailed. Full log disproves the misleading multi-line step label (apt update); failures are stale grammar assertions, a real book-only description idempotency defect, and an outdated exact private-preview cost fingerprint. Fixed those cases without relaxing the real daily quota. The preview cost now includes the advert and enforces bounded Google/Aura units and request counts; no production/preview was generated.
- Owner confirms the former video #1 was deleted before its public release. New-edition outbox remains empty; STEP 19 snapshot is retained. Eduteca homepage publicly lists the correct product at EUR 9.99; product detail page could not be fetched independently, so purchase/delivery not verified.
- Both pauses remain in effect. The owner renewed YouTube consent; read-only distribution health verification requested against the empty queue. Do not treat the new grant as validated until a fresh report confirms edit/upload.
