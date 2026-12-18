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

## Private previews and speech checks

Apply the preview migration after substituting PROJECT_REF. Deploy lesson-preview with the same worker digest as lesson-store and the SHA-256 digest of the Vault value mandarin_preview_cleanup. JWT verification is handled by the function's separate bearer checks for upload and retention. Keep the bucket private. The authenticated /check-lesson request now saves a test MP4. Daily runs store a playable copy before committing their ZIP. Retries reuse identical MP4 paths. Audio, captions and the file checksum are verified before release.

The owner can open Storage → mandarin-previews → test or daily and create a fresh signed URL for a retained file. To retrieve an automatic seven-day link in the SQL editor, substitute the project reference in the following query. Anyone with a link can watch until it expires or the file is removed. Do not log the URL.

    select path, expires_at, 'https://PROJECT_REF.supabase.co/storage/v1' || signed_path as url
    from lesson_private.previews where expires_at>now() order by created_at desc;

Retention runs after each upload and at 03:18 UTC. It keeps three distinct MP4s per folder, removes tests after seven days and removes unregistered files after a day. Course ZIPs in mandarin-private are excluded. The renderer measures integrated loudness before encoding, targets -19 LUFS mono with a latency-compensated limiter, and audits the decoded audio against PCM, pause slots and SRT cues. The median pitch difference between original and slow Mandarin is a signal check, not certification of linguistic accuracy. See audio-qa.json inside the daily ZIP.

## English voice pair

Workers Free uses @cf/deepgram/aura-2-en. Orpheus teaches, Luna plays the conversation partner and gives listening answers. Yunxi remains the Mandarin voice. Keep the Cloudflare token in Render and apply the Aura quota migration only on Workers Free. The UTC cap is 3400 unique input characters per day including tests and failed batches. It does not account for unrelated Workers AI usage. Disable the aura row before changing plans. No Cloudflare text generation is enabled by this setting.

POST /check-voices with existing cron authentication returns a fixed two-line audio check as base64 MP3. It cannot change the lesson queue. When Aura fails or timing does not fit, the entire English track falls back to local Piper. Review the actual speakers in review.json and script.json.

## Animated edition

The directed renderer draws Alex (fox), Mia (rabbit), classroom cards, topic scenery and the cover offline. Word accents are estimates from syllable length and energy valleys. Mouth opening follows short-term amplitude. These are not phoneme or word timestamps from a recognizer. Pronunciation curves are schematic lexical contours. During listening only the waveform prompt is visible. During recall the answer is held until the countdown ends.

Both profiles use a 25 Hz clock and variable-rate H.264, AAC, optional timed text and fast start. Render and MM_COMPACT=1 use a 1280×720 canvas. The desktop profile encodes that canvas at 1920×1080 with more motion samples. A failed or oversized encode retries once at a lighter setting without calling TTS again. The package includes motion.json, audio-qa.json, the cover and SRT. The private preview is a separate MP4. To audit all lesson layouts install the test, studio and directed extras and fonts-noto-cjk, then run MM_VISUAL_AUDIT=1 python -m pytest.

### Artwork, data and audio

Characters, backdrops, logo, transitions and pentatonic score are drawn or synthesized by this project. Noto Sans CJK is provided by fonts-noto-cjk (SIL Open Font License). The fonts are not embedded in the video. The stroke medians in strokes.json are a reduced selection from hanzi-writer-data 2.0.1 (https://github.com/chanind/hanzi-writer-data), derived from Make Me a Hanzi and Arphic fonts. That separate data file retains the Arphic Public License included as ARPHICPL.TXT. When redistributing the data, keep it and the modification notice available with the license. The program draws simplified centerlines rather than replicating font outlines. Existing voice provider and voice model terms still apply.
