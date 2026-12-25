# CI/CD — Jinn

> This document describes **how Jinn's continuous integration (CI) runs**: triggers, jobs, operating-system coverage, action pinning, and security guarantees.
>
> - **What Jinn does** (product scope and safety invariants): `docs/SCOPE.md`
> - **How Jinn is built**: `docs/architecture/00-master.md`
> - **Install, format, lint, type-check, and test commands**: `CONTRIBUTING.md` §4–§5 (not repeated here)
> - **Rules for AI coding assistants**: `AGENTS.md`

---

## 1. What CI guarantees

1. Every pull request to `main` and every push to `main` is verified across **Windows, macOS, and Linux**.
2. CI runs the exact same commands contributors run locally (`CONTRIBUTING.md` §4 and §5).
3. CI never uses real API keys or real AI services; tests rely on the fakes in `03-testing.md`.
4. Every run scans repository history for leaked secrets.
5. CI installs strictly from lockfiles (`pnpm install --frozen-lockfile`, `uv sync --locked`).

---

## 2. Pinned actions and tool versions

Tool versions are read from their primary project files (`ui/.nvmrc`, `ui/package.json`, `backend/.python-version`, `backend/pyproject.toml`). Never invent action SHAs from memory.

| Action | Version | Pinned Commit SHA | Purpose |
|---|---|---|---|
| `actions/checkout` | `v7.0.1` | `3d3c42e5aac5ba805825da76410c181273ba90b1` | Repository checkout |
| `dorny/paths-filter` | `v4.0.3` | `ceb8a2b8f2d89434be7ff52d3de7ec3738c5cc9d` | Path-based UI/backend filtering |
| `actions/setup-node` | `v7.1.0` | `949feb2413d6458794dcd2491c4babbbce0c15c1` | Node.js setup and pnpm store cache |
| `pnpm/action-setup` | `v6.1.1` | `73e46992e05b19abd31f2f3c20e0e7370d762115` | pnpm setup (reads `ui/package.json`) |
| `astral-sh/setup-uv` | `v10.4.0` | `1db35dd8eee11c5894872e0b383ae6c406cf738d` | uv setup and cache (manages Python version) |
| `gitleaks/gitleaks-action` | `v3.0.0` | `e0c47f4f8be36e29cdc102c57e68cb5cbf0e8d1e` | Secret scanning |

---

## 3. Workflow files

| File | What it does | Milestone |
|---|---|---|
| `.github/workflows/ci.yml` | Change detection, lint, 3-OS test matrix, secret scan, and `CI OK` gate | M0 |
| `.github/dependabot.yml` | Weekly grouped updates for SHA-pinned GitHub Actions | M0 |
| Installer workflow | Cross-platform installer builds | M9 (planned — see §8) |

Adding new workflow files or changing CI triggers/permissions requires maintainer review.

---

## 4. Triggers, permissions, and caching

- **Triggers:** `push` to `main`, `pull_request` targeting `main`, and manual `workflow_dispatch`.
- **Concurrency:** New pushes cancel in-progress runs on PR/feature branches, but runs on `main` are never cancelled.
- **Permissions:** Least privilege — workflow default is `contents: read` and `pull-requests: read` (only `secrets` adds `pull-requests: write` for PR annotations).
- **Timeouts:** Explicit per-job `timeout-minutes` (5–20 minutes depending on job).
- **Caching:** Uses built-in caches of `actions/setup-node` (`pnpm` store) and `astral-sh/setup-uv` (`uv` cache), keyed on lockfiles.
- **Secrets:** CI uses no external API keys; only GitHub's built-in `GITHUB_TOKEN` is passed to Gitleaks.

---

## 5. Jobs in `ci.yml`

### 5.1 Change detection (`changes`)

Runs on `ubuntu-latest` to skip unaffected `ui/` or `backend/` jobs when only docs or the other stack changed. Shared config changes (`.github/workflows/**`, `.editorconfig`, `.gitattributes`) and `workflow_dispatch` trigger both.

### 5.2 Fast lint gates (`lint-ui`, `lint-backend`)

Run first on `ubuntu-latest` before spawning 3-OS test matrices:
- **`lint-ui`:** `pnpm install --frozen-lockfile`, `format:check`, `lint`, `typecheck` (in `ui/`).
- **`lint-backend`:** `uv sync --locked`, `ruff format --check .`, `ruff check .` (in `backend/`).

### 5.3 Three-OS test matrix (`test-ui`, `test-backend`)

Run after their respective lint job passes, across:

| System | Runner label |
|---|---|
| Linux | `ubuntu-latest` |
| Windows | `windows-latest` |
| macOS | `macos-latest` |

`fail-fast` is `false` so failures on one OS never cancel the other two.
- **`test-ui`:** `pnpm install --frozen-lockfile`, `pnpm run test`.
- **`test-backend`:** `uv sync --locked`, `uv run pyright`, `uv run pytest`.

### 5.4 Secret scanning (`secrets`)

- Runs on `ubuntu-latest` on every event (`push`, `pull_request`, `workflow_dispatch`) with `fetch-depth: 0` (full Git history).
- Runs `gitleaks/gitleaks-action`.
- If Gitleaks reports a secret, remove it immediately, notify maintainers, and rotate the compromised key (rewriting or deleting in a later commit does not un-expose a pushed key).

### 5.5 Required status gate (`ci-ok` / `CI OK`)

- Runs `if: always()` depending on `changes`, `lint-ui`, `lint-backend`, `test-ui`, `test-backend`, and `secrets`.
- Fails if any upstream job failed or was cancelled, while allowing path-filtered skipped jobs to pass cleanly.
- Branch protection on `main` requires `CI OK`.

---

## 6. Rules for actions and runners

- **Pin every third-party action to a full commit SHA** with a human-readable version comment next to it. Never reference mutable tags or branch names.
- **Automated SHA updates:** `.github/dependabot.yml` runs a weekly grouped check (`github-actions`) that opens PRs updating pinned commit SHAs and their `# vX.Y.Z` comments (gated by `CI OK` before merge).
- Standard CI utility actions (checkout, toolchain setup, and path filtering such as `dorny/paths-filter`) require SHA pinning and maintainer review rather than an ADR; adding a new security, scanning, or release-publishing action (such as secret scanning in `ADR-0019`) requires an approved ADR (`docs/adr/`).
- Use only the documented `-latest` runner labels (§5.3). If an upstream runner image update breaks CI, open an issue or investigate cleanly rather than silently disabling checks.

---

## 7. Cross-OS considerations

- **One command per `run` step.** Do not chain commands with `&&` (`01-repo-setup.md` §2).
- **Line endings.** `.gitattributes` enforces LF so Prettier checks do not fail on Windows.
- **Keychain.** Linux CI runners have no desktop keychain; tests always use the fake keychain (`03-testing.md`).
- **Audio.** Runners have no microphone or speaker hardware; speech tests always use fakes. Any system audio libraries required on runners in M7–M8 will be documented when those milestones are implemented.

---

## 8. Installer builds (planned for M9)

M9 packages the app per OS on the CI runners using **python-build-standalone** (via `uv`, bundled into Electron `extraResources`) and **electron-builder** (Windows NSIS, macOS `dmg`, Linux `AppImage`/`deb`, per `00-master.md` §3).

- Initial releases ship unsigned installers for testing (`docs/SCOPE.md` §12); code signing and `electron-builder` auto-update follow after M10.
- Each OS runner runs a smoke test on the built artifact verifying the bundled Python runtime starts the backend, completes the startup and WebSocket `auth` handshake, spawns a built-in stdio tool server, and exits with zero orphan processes (`03-testing.md` §7).
- Installer workflows must follow the action pinning and runner rules in §6.
