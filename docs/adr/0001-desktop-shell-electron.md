# ADR-0001: Electron as the desktop shell

**Status:** Accepted  
**Date:** 2026-11-16

## Context

Jinn needs a cross-platform desktop window that works on Windows, macOS, and Linux without requiring the user to install a runtime separately.

## Decision

We will use **Electron** as the desktop shell.

## Reasons

- Ships its own runtime — no separate install needed for the user.
- Mature ecosystem with strong cross-platform support.
- Allows the UI to be built with standard web technologies (React + TypeScript).
- Electron is restricted to the UI shell (handling only standard desktop window lifecycle and spawning/stopping the backend child process) — the backend handles all OS-level data, keychain, and tool work (`docs/architecture/07-ui.md` §1).

## Trade-offs

Electron adds to the installer size and idle RAM compared to a native app. These costs are accepted and will be measured in M10 (hardening). Numeric limits are set after the first measurement — planned in `docs/architecture/14-performance.md`.
