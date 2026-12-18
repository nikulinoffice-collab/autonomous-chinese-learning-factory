## Active directed profile

See [DIRECTED.md](DIRECTED.md) for production. The image installs the quantized Kokoro ONNX model, tokenizer, Yunxi voice and Hanzi Writer resources with pinned hashes. Mandarin clips are synthesized in a temporary directory after script approval. Orpheus and Luna are the preferred English voices. The older recorded profile below uses separate assets.

# Neural narration

The recorded profile uses Kokoro-82M v1.0, am_michael for American English and zm_yunxi for Mandarin. Clips are generated speech. No real person is being impersonated. Source weights and voice data come from [onnx-community](https://huggingface.co/onnx-community/Kokoro-82M-v1.0-ONNX/tree/1939ad2a8e416c0acfeecc08a694d14ef25f2231). See [Kokoro](https://huggingface.co/hexgrad/Kokoro-82M) for upstream credits.

Use python -m acl_factory.studio 1 example --voice recorded after installing the studio extra, FFmpeg and Noto CJK. The worker reads a single Opus file per lesson, checks SHA-256, decodes to 24 kHz mono and indexes the PCM by exact prompt. Slow exercises use tempo adjustment without changing pitch. The transcript's pinyin is preserved on screen. For speech the builder applies third-tone sandhi to adjacent third tones.

Run the Build offline Kokoro voices workflow to refresh the bank. It produces a separate voice/assets-RUN_ID branch. Copy its voicepack directory into src/acl_factory/voicepack before building the wheel. Run tools/verify_voices.py against the installed package and check the sample with a fluent reviewer before release. Missing clips fail closed. Changing the mode to draft explicitly selects synthetic eSpeak. Existing archives and upload permissions are unaffected.
