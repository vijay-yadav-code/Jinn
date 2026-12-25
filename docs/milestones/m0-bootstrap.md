# M0 — Bootstrap

> **Progress:** Tracked in [STATUS.md](../../STATUS.md)

## Goal & References

Set up the Jinn repository structure, independent `ui/` and `backend/` toolchains with lockfiles, placeholder tests, contributor templates, and cross-platform CI across Windows, macOS, and Linux. This milestone includes no application features.

- **References:** `docs/architecture/00-master.md`, `docs/architecture/01-repo-setup.md`, `docs/architecture/02-ci-cd.md`, `docs/architecture/03-testing.md`, `docs/architecture/04-conventions.md`

---

## Out of Scope

- Application source code (`ui/src/`, `backend/` app packages, Electron, React, Vite, FastAPI runtime).
- Packaging or installer workflows (deferred to M9).
- Any unapproved runtime or test dependencies.

---

## Tasks

### Task 1: Repository baseline & contributor templates

**Goal:** Establish cross-platform Git/editor defaults, ignore rules, project overview, license, and GitHub issue/PR templates.

**Done when:**
- `.gitattributes`, `.editorconfig`, and `.gitignore` enforce LF line endings, consistent indentation, and ignore rules without ignoring lockfiles.
- `LICENSE` (AGPL-3.0) and `README.md` exist at the repository root.
- `.github/pull_request_template.md` and `.github/ISSUE_TEMPLATE/` forms guide contributors cleanly.

### Task 2: Backend Python toolchain & placeholder test

**Goal:** Initialize the `backend/` project with `uv`, Ruff, pyright, and pytest so formatting, linting, typing, and tests run cleanly from the lockfile.

**Done when:**
- `backend/.python-version`, `backend/pyproject.toml`, and `backend/uv.lock` are committed and `uv sync --locked` passes without modifying the lockfile.
- A placeholder test exists in `backend/tests/` and all backend checks (`ruff format --check`, `ruff check`, `pyright`, `pytest`) pass.

### Task 3: UI TypeScript toolchain & placeholder test

**Goal:** Initialize the `ui/` project with `pnpm`, Prettier, ESLint, TypeScript, and Vitest so formatting, linting, type checking, and tests run cleanly from the lockfile.

**Done when:**
- `ui/.nvmrc`, `ui/package.json`, `ui/pnpm-workspace.yaml`, `ui/pnpm-lock.yaml`, `ui/tsconfig.json`, `ui/eslint.config.mjs`, and `ui/.prettierignore` are committed and `pnpm install --frozen-lockfile` passes without modifying the lockfile.
- A placeholder test exists in `ui/tests/` and all UI checks (`format:check`, `lint`, `typecheck`, `test`) pass.

### Task 4: Three-OS CI pipeline & secret scanning

**Goal:** Configure GitHub Actions to run UI and backend checks across Windows, macOS, and Linux, scan repository history for leaked secrets, and expose a single `CI OK` status gate.

**Done when:**
- `.github/workflows/ci.yml` pins all actions to full commit SHAs and runs path-filtered lint, 3-OS test matrices (`fail-fast: false`), Gitleaks secret scanning, and `CI OK`.
- All CI jobs pass on Windows, macOS, and Linux, and failing tests reliably turn CI red.
