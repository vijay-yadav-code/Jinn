# Repo Setup — Jinn

> This document describes **how the Jinn repository is structured at its baseline**: pinned environment files, independent `ui/` and `backend/` toolchain configs, root configuration files, and ignore/line-ending policies.
>
> - **What Jinn does** (product scope and safety invariants): `docs/SCOPE.md`
> - **How Jinn is built** (system overview, pluggable interfaces, delivery roadmap): `docs/architecture/00-master.md`
> - **Contributor setup, package/check commands, and Git/PR workflow**: `CONTRIBUTING.md`
> - **Live project progress**: `STATUS.md`
> - **Rules for AI coding assistants**: `AGENTS.md`

---

## 1. Pinned environment values

Never invent these values from memory. Keep version numbers in one primary place so updates never drift out of sync:

| Value | Used for | Where it lives | Current value |
|---|---|---|---|
| Python version | Backend development and CI | `backend/.python-version` (mirrored in `requires-python` inside `backend/pyproject.toml`) | `3.12` |
| Node.js version | UI development and CI | `ui/.nvmrc` | `24` |
| pnpm version | UI package manager | `ui/package.json` (`packageManager`) | `12.23.0` |
| uv version | Backend package manager | `backend/pyproject.toml` (`[tool.uv].required-version`) | `>=0.13.10` |
| GitHub repository URL | `README.md`, CI badges | `README.md` | `https://github.com/vijay-yadav-code/Jinn` |
| License | `LICENSE` file | `LICENSE` | `Official AGPL-3.0 license` |

CI reads directly from these primary files rather than duplicating version numbers. Whenever you update a primary version file, update its tool-required mirror if one exists.

---

## 2. Independent project toolchains

There is **no** root `package.json` and no root Python project file — `ui/` and `backend/` are independent projects (`00-master.md` §6):

| Area | Package manager | Manifest & lockfile | Tool config files |
|---|---|---|---|
| `ui/` | `pnpm` | `ui/package.json`, `ui/pnpm-lock.yaml` | `ui/.nvmrc`, `ui/pnpm-workspace.yaml`, `ui/tsconfig.json`, `ui/eslint.config.mjs`, `ui/.prettierignore` |
| `backend/` | `uv` | `backend/pyproject.toml`, `backend/uv.lock` | `backend/.python-version` |

- Development and CI run identically on **Windows, macOS, and Linux**. Run each command on its own line (do not chain commands with `&&`, because older shells such as Windows PowerShell 5.1 do not support it).
- Docker, Redis, and external database servers are **not** used.
- First-time install steps, lockfile rules, dependency commands, and format/lint/type-check/test commands are maintained in `CONTRIBUTING.md` §3–§5 (not duplicated here).

---

## 3. Files at the repository root

| File | What it holds |
|---|---|
| `README.md` | Project overview, safety summary, system diagram, and quick start |
| `CONTRIBUTING.md` | Contributor prerequisites, setup, dependency/check commands, and Git/PR workflow |
| `STATUS.md` | Single live tracker for milestone and task progress |
| `AGENTS.md` | Working rules for AI coding assistants |
| `LICENSE` | Official AGPL-3.0 license text |
| `.gitignore` | Files Git must ignore (see below) |
| `.gitattributes` | Forces LF line endings on text files (`* text=auto eol=lf`) for cross-OS consistency |
| `.editorconfig` | UTF-8, LF, final newline, no trailing spaces (except `.md`), 2-space indent (4 spaces for `.py`) |
| `.github/` | CI workflows (`workflows/`), Dependabot (`dependabot.yml`), issue templates (`ISSUE_TEMPLATE/`), and `pull_request_template.md` |

### What `.gitignore` covers

- Dependency folders: `node_modules/`, `.venv/`.
- Build output: `dist/`, `build/`.
- Tool caches: `__pycache__/`, `.pytest_cache/`, `.ruff_cache/`.
- Secrets: `.env` and `.env.*`.
- Local model files (e.g. `models/`, `*.onnx`, `*.bin`, `*.gguf`) so test downloads inside the repo are never committed.
- Local databases and log files (`*.db`, `*.sqlite`, `*.log`).
- OS and editor files: `.DS_Store`, `Thumbs.db`, `.idea/`.

Lockfiles (`ui/pnpm-lock.yaml`, `backend/uv.lock`) are **never** ignored and must always be committed.

---

## 4. Workflow and maintenance rules

- **Contributor commands & Git/PR rules:** Maintained in `CONTRIBUTING.md` (§4–§7) and `AGENTS.md` (§1–§2 for AI coding assistants).
- **Progress tracking:** Maintained solely in `STATUS.md` so `docs/` files remain stable permanent references.
- **Changes to baseline setup:** Changes to pinned environment files, root config files, or repository layout require maintainer review. If a documented tool or command fails on your platform, report the exact command and error rather than silently altering workflows or weakening checks.
