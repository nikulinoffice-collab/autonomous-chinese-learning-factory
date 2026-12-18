# Mandarin Minutes

The directed profile is a 30-lesson private course. It uses twelve timed sections and the existing 21 registry identities. production_team.py records the evidence for each role in roles.json. Roles are ordinary Python functions and checks sharing a process, not 21 independent model sessions. The separate Ruflo integration still exercises a two-turn scenario.

Set STUDIO_VOICE=directed on the Docker service. The previous recorded profile remains available. Piper 1.3.0 (GPL-3.0-or-later) and [Joe](https://huggingface.co/rhasspy/piper-voices/tree/main/en/en_US/joe/medium) are used for newly composed American English. The Joe model card identifies the dataset as CC0. The Docker build verifies both downloads by SHA-256. Keep the upstream licenses when distributing. Mandarin comes from the exact Yunxi recordings in the bundled curriculum. New Mandarin phrases require rebuilding the pack. The English contours are deliberately small. No pitch shifting is applied to Mandarin.

For local acceptance with Python 3.12, FFmpeg and Noto CJK, install .[directed,studio,test], set PIPER_MODEL to a writable path ending in en_US-joe-medium.onnx and run python tools/fetch_joe.py. In an empty directory run the following command with a fresh destination.

    STUDIO_VOICE=directed python -c 'from pathlib import Path; from acl_factory.autonomous import build; print(len(build(Path.cwd(),1)))'

Use ZAI_API_KEY for glm-4.7-flash and/or OPENROUTER_API_KEY for openrouter/free with a zero-spend account. Verify the free designation before enabling. No key is required for the built-in story bank. Only the scene, two role-play prompts, transition and feedback are editable by models. The teacher's structure, facts, answers, review and timings are controlled by code. With both providers available the second provider reviews the first. One provider can review its own draft. An invalid review, missing key, timeout, quota or timing failure can select local content. Responses are cached per worker process by lesson and day. The local SQLite usage counter resets when the ephemeral worker is replaced. The GitHub acceptance job uses its own environment and does not copy credentials to Render.

The private ZIP includes script.json with actual spoken text and delivery directions. Keep this file off screen during recall. Review meaning, pronunciation and rights before publication. No uploader runs in directed mode.
