## Summary

<!-- What does this PR do, and why? Keep it to 1-3 sentences. -->

## Related

<!-- Milestone (e.g. M0 — Bootstrap) or issue link (e.g. Closes #12). -->

## Checks

<!-- Run the checks from CONTRIBUTING.md §5 before opening the PR. -->

- [ ] **UI** checks pass, or UI was not changed: `pnpm run format:check`, `pnpm run lint`, `pnpm run typecheck`, `pnpm run test`
- [ ] **Backend** checks pass, or backend was not changed: `uv run ruff format --check .`, `uv run ruff check .`, `uv run pyright`, `uv run pytest`

## Checklist

- [ ] Focused, logical commits (`type(scope): summary`); lockfiles updated if dependencies changed
- [ ] Clean, typed, documented code (`docs/architecture/04-conventions.md`) — no magic values, raw protocol strings, `print`/`console.log`, or `TODO`s
- [ ] OS-specific code lives only in OS adapters or Electron main lifecycle/launcher
- [ ] User-facing errors are friendly, and tests use fakes only (no real APIs, keys, keychain, or audio)
- [ ] No secrets, `.env` files, model files, or build outputs committed
