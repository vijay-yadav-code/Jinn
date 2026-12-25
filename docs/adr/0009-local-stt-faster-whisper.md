# ADR-0009: faster-whisper with model small.en for local STT

**Status:** Accepted  
**Date:** 2026-11-23

## Context

Jinn offers local speech-to-text alongside OpenAI STT. The local model must run efficiently on a CPU (no GPU required), load into RAM quickly upon microphone activation, transcribe with low latency between speech pauses, and produce accurate English transcriptions.

## Decision

We will use **faster-whisper** with the **`small.en` model** for local STT.

## Reasons

- faster-whisper is a CTranslate2-based reimplementation of OpenAI Whisper — significantly faster and lighter than the original on CPU.
- `small.en` is English-only, which halves the model size compared to the multilingual `small` model, and improves accuracy for English input.
- The model runs entirely on CPU — no GPU required, meeting the 8 GB RAM / no-GPU minimum target.

## Trade-offs

`small.en` is accurate for clear speech but may struggle with heavy accents or background noise. The `medium.en` model is more accurate but slower to load — if users report accuracy problems, switching models is a catalog update, not a code change. Running `faster-whisper` in a separate child process so unloading cleanly frees RAM (M7) is decided in `ADR-0017` (`0017-stt-separate-process.md`).
