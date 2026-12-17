# Phase 0 environment audit

Date: 2026-12-17 (Europe/Moscow)

## Available

- Windows 10 IoT Enterprise LTSC 10.0.19044
- Intel Core i7-6500U, 2 cores / 4 threads
- 15.9 GB RAM (about 7.9 GB free during audit)
- NVIDIA GeForce GTX 950M 4 GB and Intel HD Graphics 520
- Python 3.14.3, Node.js 26.15.0, npm 11.21.3
- Git 2.51.0, GitHub CLI 2.98.0
- Ruflo 3.88.0: runtime and stdio MCP healthy; persistent swarm creation works
- Codex tools, skills, installed MCP connectors, Context Mode, Code Review Graph

## Missing or blocked

- Docker, FFmpeg, and Ollama are not installed or not on `PATH`.
- Ruflo agents can be registered but cannot execute an LLM task: no Anthropic, OpenRouter, or Ollama provider is configured.
- The workspace started empty and was not a Git repository.
- YouTube OAuth credentials and channel authorization have not been provided.

## Stack decision

The baseline is Python 3.11+ with only the standard library, SQLite for durable local state, typed provider protocols, pytest for tests, and FFmpeg as a later optional rendering dependency. External LLM, TTS, image, analytics, and YouTube adapters remain replaceable. This fits the machine, works without a GPU, avoids paid lock-in, and supports offline CI.

Recommended optional providers: Ollama/llama.cpp for local text models; Gemini or Groq free tiers as fallbacks; Kokoro or Piper for TTS; Whisper for transcription checks; FFmpeg plus Remotion or Manim for composition. Every remote service requires quota-aware routing and a local/mock fallback.

