# Mandarin Minutes

The directed profile is a 30-lesson private course. It uses twelve timed sections and the existing 21 registry identities. production_team.py records the evidence for each role in roles.json. Roles are ordinary Python functions and checks sharing a process, not 21 independent model sessions. The separate Ruflo integration still exercises a two-turn scenario.

Set STUDIO_VOICE=directed on the Docker service. The previous recorded profile remains available. Piper 1.3.0 (GPL-3.0-or-later) and [Joe](https://huggingface.co/rhasspy/piper-voices/tree/main/en/en_US/joe/medium) are used for newly composed American English. The Joe model card identifies the dataset as CC0. The Docker build verifies both downloads by SHA-256. Keep the upstream licenses when distributing. Mandarin comes from the exact Yunxi recordings in the bundled curriculum. New Mandarin phrases require rebuilding the pack. The English contours are deliberately small. No pitch shifting is applied to Mandarin.

For local acceptance with Python 3.12, FFmpeg and Noto CJK, install .[directed,studio,test], set PIPER_MODEL to a writable path ending in en_US-joe-medium.onnx and run python tools/fetch_joe.py. In an empty directory run the following command with a fresh destination.

    STUDIO_VOICE=directed python -c 'from pathlib import Path; from acl_factory.autonomous import build; print(len(build(Path.cwd(),1)))'

The writer returns 22 English fields covering the twelve sections. Mandarin, pinyin, answer placement, numbering and lesson topics are curriculum controlled. A distinct model must approve the draft including tones and usage. Four calls maximum per build, including one rewrite. Invalid output, insufficient routes, unavailable reservations or speech overflow select the offline script.

The private ZIP includes script.json with actual spoken text and delivery directions. Keep this file off screen during recall. Review meaning, pronunciation and rights before publication. No uploader runs in directed mode.

Apply the lesson_quota migration and deploy lesson-quota using the same bearer digest as lesson-store. Only service_role can invoke the RPC. Render reserves before sending and retains reservations after failures. Each provider has seven requests per rolling day, at most 4000 estimated units per call and 8000 per minute. Requests expire from history on subsequent reservations after 30 days. These are conservative application limits, not provider billing units. Local development uses SQLite.

GLM-4.7-Flash and openrouter/free (zero price filter) are preferred. Groq GPT OSS 20B and Cloudflare GPT OSS 120B require explicit free-only account confirmation. Set enabled per provider in lesson_private.limits only after verifying no paid overage. Disable before changing plans. Local runs cannot access these two reserve routes in lesson mode.

Authenticated POST /check-lesson builds lesson two in temporary storage and logs the route, review decision and verified archive size. It shares the production lock and quotas but never uploads or advances the course. Use the same bearer authentication as /daily.
