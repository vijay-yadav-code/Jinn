# ADR-0010: pnpm for UI packages, uv for backend packages

**Status:** Accepted  
**Date:** 2026-11-20

## Context

The project has two separate package ecosystems: a Node.js/TypeScript UI and a Python backend. Each needs a package manager that produces a lockfile with pinned versions.

## Decision

We will use **pnpm** for the UI and **uv** for the backend.

## Reasons

**pnpm:**
- Faster than npm and yarn, uses a content-addressable store to avoid duplicate packages.
- Produces a strict `pnpm-lock.yaml` lockfile with pinned versions.

**uv:**
- Significantly faster than pip for dependency resolution and installation.
- Produces a `uv.lock` file with pinned versions for all direct and transitive dependencies.
- Written in Rust — reliable and actively maintained.

## Trade-offs

Both are newer tools. If a contributor is unfamiliar, `CONTRIBUTING.md` covers contributor setup and daily commands, while `docs/architecture/01-repo-setup.md` documents the pinned toolchain files. Neither tool changes how dependencies are declared (`package.json` / `pyproject.toml`) — only how they are installed.
