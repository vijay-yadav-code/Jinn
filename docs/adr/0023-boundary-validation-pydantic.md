# ADR-0023: Pydantic for trust-boundary validation

**Status:** Accepted  
**Date:** 2026-12-25

## Context

The backend validates external JSON inputs at trust boundaries (`settings.json`, WebSocket frames, and the M2 provider catalog) while keeping internal streaming structures inside `AgentLoop` lightweight (`docs/architecture/04-conventions.md` §4, `06-backend-agent.md` §1).

## Decision

We will use **Pydantic** (`BaseModel`) at external trust boundaries, paired with immutable Python `@dataclass(frozen=True, slots=True)` models for internal domain types.

## Reasons

- Integrates naturally with FastAPI (`ADR-0003`) and strict `pyright` type checking (`ADR-0015`).
- Enforces strict schema validation (such as `extra="forbid"` and field validators) on untrusted JSON payloads without manual boilerplate.
- Keeps internal `AgentLoop` / `LLMProvider` streaming events zero-overhead via standard `@dataclass` models.

## Trade-offs

Adds `pydantic` as a runtime backend dependency and requires maintaining two model styles (Pydantic at boundaries, dataclasses internally). This split keeps boundary parsing strict while keeping the internal loop clean and dependency-light.
