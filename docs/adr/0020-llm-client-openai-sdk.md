# ADR-0020: Official OpenAI Python SDK for OpenAI-compatible LLM calls

**Status:** Accepted  
**Date:** 2026-12-03

## Context

`OpenAICompatProvider` needs to call OpenAI-compatible chat-completions endpoints (such as OpenAI cloud and local Ollama) with streaming responses and tool calls. We must choose between the official `openai` Python SDK and implementing raw HTTP/SSE parsing over `httpx`.

## Decision

We will use the official **`openai` Python SDK** (`AsyncOpenAI` configured with `base_url`, `api_key`, and `model`) inside `OpenAICompatProvider`, sitting behind the `LLMProvider` interface.

## Reasons

- Handles HTTP transport, SSE chunk parsing, typed request/response models, and typed SDK exception classes cleanly while letting `OpenAICompatProvider` configure granular `httpx.Timeout` limits and disable silent retries (`max_retries=0`) per `docs/architecture/06-backend-agent.md` §3.
- Supports both OpenAI (`https://api.openai.com/v1`) and local Ollama (`http://localhost:11434/v1`) through `base_url` parameterization without duplicating client code.
- Keeps the dependency isolated behind `LLMProvider` so non-OpenAI-compatible providers can plug in separately later.

## Trade-offs

Adds the `openai` package (and its `httpx` dependency) instead of writing custom raw SSE parsing. `OpenAICompatProvider` still implements normalization on top of SDK stream chunks (indexed tool-call fragment assembly, fallback IDs, malformed JSON handling, and finish-reason edge cases) to shield the agent loop from provider quirks (`docs/architecture/06-backend-agent.md` §3).
