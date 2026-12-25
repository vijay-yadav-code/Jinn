# ADR-0018: kokoro-onnx for local TTS

**Status:** Accepted  
**Date:** 2026-11-24

## Context

Jinn offers local text-to-speech alongside OpenAI TTS. The local TTS must be an AI neural model (not a traditional engine like pyttsx3), run efficiently on CPU with no GPU required, produce natural-sounding speech, and work on Windows, macOS, and Linux.

## Decision

We will use **kokoro-onnx** for local TTS. Like local STT (`ADR-0017`), it runs in a **separate child process** started and managed by the backend so unloading frees RAM cleanly.

## Reasons

- **High-quality neural TTS.** Kokoro produces natural, human-like speech — far ahead of traditional TTS engines.
- **Lightweight.** Base model is ~300 MB; quantized versions go down to ~80 MB. Fits the 8 GB RAM minimum target.
- **CPU-first with ONNX Runtime.** Runs efficiently on CPU — no GPU required. Fast enough for near real-time generation.
- **Multi-voice support.** Ships with diverse speaker voices and styles, which map naturally to Jinn's catalog voice entries.
- **Permissive licence.** The Python library is MIT-licensed; the model weights are Apache 2.0. Both are compatible with Jinn's AGPL-3.0 licence.
- **Cross-platform.** ONNX Runtime runs on Windows, macOS, and Linux without platform-specific code.

## Trade-offs

kokoro-onnx is a newer project than alternatives like Piper. If maintenance stalls, switching to another ONNX-based TTS model is a catalog and adapter change, not an architecture change — the TTS adapter interface stays the same. The specific curated voice selection is added to the catalog when TTS support is implemented (M8).
