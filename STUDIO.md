## Active directed profile

See [DIRECTED.md](DIRECTED.md) for production. The image installs the quantized Kokoro ONNX model, tokenizer, Yunxi voice and Hanzi Writer resources with pinned hashes. Mandarin clips are synthesized in a temporary directory after script approval. Orpheus and Luna are the preferred English voices. The older recorded profile below uses separate assets.

# Supervised Mandarin studio

Run on a private Linux host with Python 3.11 or 3.12, FFmpeg (libx264, AAC), ffprobe and fonts-noto-cjk. No credentials are needed for a synthetic draft.

    python -m pip install -e '.[studio,test]'
    python -m pytest
    python -m acl_factory.studio 1 /tmp/tea-preview

Choose a fresh output directory. Review lesson.mp4, lesson.srt, cover.png and review.json. The draft uses eSpeak NG. The deterministic exercise script reads the curriculum directly. The Ruflo integration, encrypted pilot queue and existing workflows are unchanged. No model output is trusted as new curriculum.

## Persistent worker

Install the voice extra for Kokoro (am_michael and zm_yunxi). Provision model weights and language resources in a trusted environment. Confirm voice and font rights and review pronunciation with a fluent speaker before accepting any package. The neural path needs a real worker test. It fails on missing dependencies or overlong speech. There is no automatic substitution of draft audio.

Example crontab on a provisioned server with the package installed in /srv/mandarin/venv and a private persistent volume. Set the server clock to UTC.

    23 14 * * * /srv/mandarin/venv/bin/python -m acl_factory.delivery /srv/lessons daily --voice kokoro

Use separate roots for drafts and neural packages. The worker renders at most one package per New York date and stops after 30. Completion means a rendered preview, independent of upload. A failed render can be retried on the next invocation. Keep the volume backed up. Use one host and a filesystem supporting flock and atomic rename.

From an authenticated SSH client on a phone, use touch /srv/lessons/PAUSE to stop future renders. Remove that marker to resume. Download previews over SFTP. For revision, pause and archive the complete latest unsubmitted package outside the root before rerendering. Never move an upload journal out of the active set. Review factual accuracy, pronunciation, pacing, licenses, privacy and channel policy again after edits.

    python -m acl_factory.delivery /srv/lessons status

## Optional private upload

Install the youtube extra. On a separate trusted operator session set YOUTUBE_TOKEN_FILE to a protected Google authorized-user JSON outside the repository with upload and read access for the intended channel. Never supply this credential to cron. Verify the channel first. Only the operator should have write access. The hash binds the reviewed bytes, it does not authenticate the reviewer.

    python -m acl_factory.delivery /srv/lessons private --number 1 --approve-reviewed-package HASH_FROM_STATUS
    python -m acl_factory.delivery /srv/lessons stats --number 1

Only the MP4, title and description are submitted. Privacy is fixed to private. Statistics are basic video counters. An unknown receipt blocks further submission. Inspect YouTube Studio and reconcile the ID manually before any retry. No automatic cross-process upload resume, public release, phone notifications or channel analytics. Seven real scheduled days and live OAuth validation remain outstanding.
