# Pedagogical clarity — 28 December 2026

Scope: shared written-lesson renderer (method 2), 1,750 locked lessons. No changes to the locked catalogue, existing recordings, provider configuration, production scheduler, publication, database, or visual identity. Legacy method stays unchanged.

- Lesson 1 introduces Pinyin, written tone marks, tone colors, reassurance, and the neutral tone before the first dialogue.
- Particle cards keep the grammatical function on the word and show the contextual meaning on the short expression. If no independently approved translation of a fragment is available, the larger sentence is explicitly labeled instead of guessing a translation.
- Grammar narration uses the approved examples; an example displays the actual word order and highlights the focus word. The first adjective construction distinguishes subject, degree adverb and adjective. Two-row cards can display the same structural annotation; ambiguous or unusually long patterns retain their approved explanation instead of inventing roles.
- Personal response support fades by HSK level; HSK 1 supplies compatible already taught examples where available, HSK 2 supplies the beginning, HSK 3 a keyword where possible, HSK 4+ no answer scaffold. Story lessons keep their existing independent recall.
- The all-catalogue regression checks the new contextual labels, cards and prompt rules. Existing gates retain duration, practice, locked text, and archive constraints.

Deployment gate: run the existing offline acceptance suite (especially test_written_lessons.py and test_beginners.py), check first-Mandarin latency and duration, verify real visual samples, and deploy only after green checks. Do not pause or modify the live service in order to validate this branch.
