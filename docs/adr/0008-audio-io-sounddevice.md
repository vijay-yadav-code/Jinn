# ADR-0008: sounddevice for microphone input and speaker output

**Status:** Accepted  
**Date:** 2026-11-20

## Context

The backend needs to record audio from the microphone for STT and play audio through the speakers for TTS. This must work on Windows, macOS, and Linux without the user installing anything extra.

## Decision

We will use **sounddevice** for all audio input and output in the backend.

## Reasons

- sounddevice is a thin Python wrapper around PortAudio, which supports all three operating systems.
- It handles both recording and playback, so one library covers both STT and TTS audio needs.
- No audio data travels over the WebSocket — the backend owns the microphone and speakers entirely.

## Trade-offs

sounddevice/PortAudio may require a system audio library on some Linux distributions. Required Linux audio packages and CI runner setup will be documented when M7–M8 are implemented (`docs/architecture/02-ci-cd.md` §7).
