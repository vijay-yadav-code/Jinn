# Contributing to Jinn

Thank you for contributing to **Jinn**! This guide covers everything you need to set up your environment, run checks, follow repository conventions, and submit a pull request.

- **Product scope and safety rules:** [docs/SCOPE.md](docs/SCOPE.md)
- **System architecture:** [docs/architecture/00-master.md](docs/architecture/00-master.md)
- **Rules for AI coding assistants:** [AGENTS.md](AGENTS.md)

---

## 1. Prerequisites

Jinn is developed and verified across **Windows, macOS, and Linux**. You will need:

| Tool | Purpose | Where version is pinned |
|---|---|---|
| **Git** | Version control | — |
| **Node.js** | Runs the UI toolchain | `ui/.nvmrc` |
| **pnpm** | UI package manager | `ui/package.json` (`packageManager`) |
| **uv** | Backend package manager (also manages Python) | `backend/pyproject.toml` (`[tool.uv].required-version`) and `backend/.python-version` |

Docker, Redis, and external database servers are **not** used.

> **Shell compatibility tip:** Run each command on its own line rather than chaining commands with `&&`, so instructions work identically across Windows PowerShell 5.1, macOS, and Linux.

---

## 2. Repository layout

`ui/` and `backend/` are independent projects — there is no root `package.json` or root `pyproject.toml`.

```text
jinn/
├── README.md
├── CONTRIBUTING.md         this guide
├── STATUS.md               live milestone and task progress
├── AGENTS.md               working rules for AI coding assistants
├── LICENSE                 AGPL-3.0
├── .github/                CI workflows, issue templates, PR template
├── docs/                   scope, architecture specs, ADRs, milestones
├── ui/                     Electron + React + TypeScript (pnpm)
└── backend/                Python + FastAPI + MCP tool servers (uv)
```

---

## 3. First-time setup

1. Install **Git**, **Node.js**, **pnpm**, and **uv** (Section 1).
   - You do **not** need to install Python separately — `uv` downloads the pinned Python version automatically.
   - Optional: Node version managers such as `fnm` or `nvm` can read `ui/.nvmrc` automatically.
2. Fork [vijay-yadav-code/Jinn](https://github.com/vijay-yadav-code/Jinn) on GitHub, then clone your fork and add the `upstream` remote (maintainers with write access can clone the repository directly):

```bash
git clone https://github.com/<your-username>/Jinn.git
cd Jinn
git remote add upstream https://github.com/vijay-yadav-code/Jinn.git
```

3. Install dependencies from the lockfiles:

Inside `ui/`:

```bash
pnpm install --frozen-lockfile
```

Inside `backend/`:

```bash
uv sync --locked
```

`uv sync --locked` automatically creates `backend/.venv`. You do not need to create or manually activate a virtual environment — `uv run` commands (Section 5) use `backend/.venv` automatically.

4. Run all local checks (Section 5) in both `ui/` and `backend/` to verify your environment.

### Editor setup (optional — VS Code / Antigravity / Cursor)

- Open the **repository root** and install the prompted extension recommendations from `.vscode/extensions.json`.
- The shared `.vscode/settings.json` stays cross-platform: it points `basedpyright` and `ruff` at `backend/pyproject.toml`, scopes ESLint to `ui/`, and excludes `.venv` and `node_modules` from file watchers.
- Once after `uv sync --locked`, run **Python: Select Interpreter** from the Command Palette and choose `backend/.venv` (`backend/.venv/bin/python` on macOS/Linux, `backend\.venv\Scripts\python.exe` on Windows). VS Code stores that choice locally rather than in Git.
- Do **not** commit OS-specific interpreter paths or baseline suppression files (such as `basedpyright --writebaseline`). The commands in Section 5 remain the source of truth for checks.
- **Troubleshooting:** If the `Python Environments` extension (`ms-python.vscode-python-envs`) hangs or resets the interpreter (for example, `pet` errors such as `Failed to parse refresh Array [Null]` or `glob expansion exceeded the limit of 10000 filesystem candidates`), add `"python.useEnvironmentsExtension": false` and `"python.locator": "js"` to your **User** `settings.json` and reload the window.

---

## 4. Package managers and lockfiles

| Project | Package manager | Manifest | Lockfile |
|---|---|---|---|
| `ui/` | `pnpm` | `ui/package.json` | `ui/pnpm-lock.yaml` |
| `backend/` | `uv` | `backend/pyproject.toml` | `backend/uv.lock` |

### Rules

1. Add or remove dependencies **only** with the commands below — never edit dependency versions or lockfiles by hand.
2. Keep dependencies minimal; adding new core technologies or frameworks requires an approved ADR (`docs/adr/`).
3. Always commit the updated lockfile together with the manifest change.

Run UI commands inside `ui/` and backend commands inside `backend/`:

| Action | UI (`ui/`) | Backend (`backend/`) |
|---|---|---|
| Install from lockfile | `pnpm install --frozen-lockfile` | `uv sync --locked` |
| Add runtime dependency | `pnpm add <package>` | `uv add <package>` |
| Add dev dependency | `pnpm add -D <package>` | `uv add --dev <package>` |
| Remove dependency | `pnpm remove <package>` | `uv remove <package>` |

---

## 5. Format, lint, type-check, and test commands

Run UI commands inside `ui/` and backend commands inside `backend/`.

| Check | UI (`ui/`) | Backend (`backend/`) |
|---|---|---|
| Format check | `pnpm run format:check` | `uv run ruff format --check .` |
| Format fix | `pnpm run format` | `uv run ruff format .` |
| Lint | `pnpm run lint` | `uv run ruff check .` |
| Type check | `pnpm run typecheck` | `uv run pyright` |
| Tests | `pnpm run test` | `uv run pytest` |

The UI scripts in `ui/package.json` wrap **Prettier** (`format:check` / `format`), **ESLint** (`lint`), **`tsc --noEmit`** (`typecheck`), and **Vitest** (`test`, single run).

### Check rules

- Run **all checks** (format check, lint, type check, and tests) for every area you modified (`ui/`, `backend/`, or both) before opening or updating a PR.
- Fix the underlying code when a check fails. Never silence failures by disabling lint/type rules, altering linter configs, or skipping/weakening tests.

---

## 6. Code, testing, and safety standards

Before writing code, review [docs/architecture/04-conventions.md](docs/architecture/04-conventions.md) and [docs/architecture/03-testing.md](docs/architecture/03-testing.md). Key invariants for every contribution:

- **Backend-enforced safety:** Never rely on prompts or the AI model for security boundaries. Shell commands, file writes/deletes, installs, system changes, outbound web tools (`web_fetch`, `web_search`), other outbound data actions, and **all** third-party MCP tools (regardless of `readOnlyHint`) require backend-enforced user approval.
- **No secrets in code or logs:** API keys live only in the OS keychain. Never commit `.env` files, API keys, credentials, or model weights (CI enforces secret scanning via Gitleaks).
- **Fakes in automated tests:** Automated tests must never call real AI APIs, use real keys, or touch real OS keychains or audio hardware.
- **Cross-platform by default:** Write code that works cleanly on Windows, macOS, and Linux — use `pathlib`, explicit `encoding="utf-8"`, argument-list process launches, and the OS adapter boundaries (`OSAdapter` / `ToolOSAdapter`, aside from Electron main lifecycle/launcher checks per [docs/architecture/07-ui.md](docs/architecture/07-ui.md) §1).
- **Friendly errors:** User-facing errors explain what happened and what to do next, without leaking stack traces, local file paths, or secrets.

---

## 7. Git and pull request workflow

### Branches

- `main` always stays green on Windows, macOS, and Linux. Do not push directly to `main`; all changes land via pull requests.
- Keep your local `main` synced with `upstream/main`, then create a focused branch from `main` using lowercase hyphenated names:
  - `feat/<short-name>` — new features
  - `fix/<short-name>` — bug fixes
  - `docs/<short-name>` — documentation updates
  - `chore/<short-name>` or `refactor/<short-name>` — maintenance or refactors
- Never force-push to `main` or rewrite shared branch history.

### Commits

- **PRs use Rebase and merge:** Jinn preserves individual commits instead of squashing PRs, so **every commit on your branch lands directly in `main`**. Keep every commit clean, self-contained, and compliant with the format below (never leave `"wip"`, `"fix typo"`, or `"review fixes"` commits — clean them up on your branch before pushing/updating a PR).
- Keep commits focused — one logical change per commit.
- Format: `type(scope): summary` (omit `(scope)` for documentation updates: `docs: summary`).
  - **Allowed types:** `feat`, `fix`, `docs`, `test`, `chore`, `ci`, `refactor`
  - **Common scopes:** `ui`, `backend`, `repo`, `ci`
  - **Summary:** lowercase, imperative mood, at most **72 characters**, no trailing period.
- Examples:
  - `feat(backend): stream tokens over websocket`
  - `fix(ui): preserve partial response on cancel`
  - `docs: add architecture mermaid diagram`

### Pull requests

1. Keep PRs small and focused (typically one issue or logical task).
2. If your PR completes a milestone task, update [STATUS.md](STATUS.md) before pushing (keep `docs/` for permanent specifications and ADRs only).
3. Push your branch to your fork (`origin`) and open a pull request targeting `main` on `vijay-yadav-code/Jinn`.
4. Fill out [.github/pull_request_template.md](.github/pull_request_template.md) and link the related issue (or use `.github/ISSUE_TEMPLATE/` when opening issues).
5. Ensure all local checks pass (`ui/`, `backend/`, or both).
6. Wait for the three-OS CI pipeline (`CI OK` across Linux, Windows, macOS, plus Gitleaks secret scan) to pass before the maintainer merges via **Rebase and merge**.

---

## 8. License

By contributing to Jinn, you agree that your contributions will be licensed under the **GNU Affero General Public License v3.0 (AGPL-3.0)** — see [LICENSE](LICENSE).
