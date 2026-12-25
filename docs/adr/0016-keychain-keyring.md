# ADR-0016: keyring for OS keychain access

**Status:** Accepted  
**Date:** 2026-11-24

## Context

Jinn stores API keys only in the OS keychain — never in plain text, config files, or the database. The keychain access must work on Windows, macOS, and Linux with a single interface, fitting the OS adapter pattern.

## Decision

We will use the **keyring** Python library for all keychain operations.

## Reasons

- Cross-platform with one API: `set_password()`, `get_password()`, `delete_password()`.
- Uses the native OS keychain on each platform — Windows Credential Locker, macOS Keychain, Linux Secret Service / KWallet.
- Well-maintained, battle-tested in thousands of production projects.
- Fits the OS adapter pattern naturally — keyring handles OS detection internally, so the OS adapter needs only a thin wrapper.

## Trade-offs

On Linux distributions without an active keyring daemon (including headless CI runners), `keyring` can fall back to fail, null, or plaintext backends. Jinn must reject insecure or unavailable backends and show a friendly error instructing the user to enable a system keychain (Secret Service or KWallet), while automated tests use `FakeOSAdapter` (`docs/architecture/03-testing.md` §4.2, `13-os-adapter.md`).
