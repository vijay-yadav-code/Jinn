# ADR-0024: python-build-standalone and electron-builder for packaging

**Status:** Accepted  
**Date:** 2026-12-25

## Context

Jinn must ship cross-platform desktop installers for Windows, macOS, and Linux (`docs/SCOPE.md` §2 & §12) that bundle both the Electron UI and the Python backend (plus MCP tool servers and local speech workers) without requiring users to install Python or Node.js separately.

## Decision

We will bundle **`python-build-standalone`** (managed via `uv`) inside Electron `extraResources` and build platform installers (Windows NSIS, macOS `dmg`, Linux `AppImage`/`deb`) with **`electron-builder`** (`docs/architecture/00-master.md` §3, `02-ci-cd.md` §8).

## Reasons

- Runs the backend, MCP stdio tool servers, and separate speech child processes as plain `python -m ...` using the exact same Python version and `uv.lock` dependencies as development, avoiding PyInstaller/freezing issues with dynamic imports and native binaries (ONNX Runtime, CTranslate2).
- `electron-builder` produces standard native installers across all three target operating systems from CI runners and supports auto-update after M10.
- Keeps packaging tools isolated from runtime application logic (introduced in M9).

## Trade-offs

Shipping a standalone Python environment alongside Electron increases installer size compared to frozen single binaries. Unsigned installers ship first for testing in M9, with installer size measured in M9/M10 (`docs/architecture/14-performance.md`) and code signing plus auto-update added after M10.
