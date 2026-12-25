# ADR-0013: GitHub Actions for CI

**Status:** Accepted  
**Date:** 2026-11-23

## Context

Every commit must be automatically checked (format, lint, tests) on Windows, macOS, and Linux to catch OS-specific issues early.

## Decision

We will use **GitHub Actions** for CI.

## Reasons

- Jinn is hosted on GitHub — Actions runs in the same place with no extra account or service.
- GitHub Actions provides hosted runners for Windows, macOS, and Linux, allowing a three-OS matrix with no extra infrastructure.
- Free for public open-source repositories.

## Trade-offs

GitHub Actions runner availability can vary. For the installer builds in M9 (`docs/architecture/02-ci-cd.md` §8), Windows, macOS, and Linux runners are needed — if runner availability or costs become an issue, self-hosted runners are an option decided by ADR at that time.
