# Project Status — Jinn

This file is the **single live tracker** for Jinn's milestone and task progress.

> **Update rule (Mandatory):** Whenever a task is completed, update `STATUS.md` **before** requesting final review or pushing the PR. Keep `docs/` (`docs/SCOPE.md`, `docs/architecture/`, `docs/adr/`, `docs/milestones/`) for permanent reference documentation — do not edit files inside `docs/` repeatedly just to track task progress. Only list task checklists for **active (`In Progress`)** milestones below; when a milestone completes, mark it `Completed` in `Milestone Overview` and remove its finished task list.

---

## Current Snapshot

- **Active milestone:** `M1 — Core App & Streaming Chat` (Task 1 complete; Tasks 2–8 pending)
- **What works today:**
  - Independent `ui/` (`pnpm`) and `backend/` (`uv`) toolchains with lockfiles and local checks
  - Three-OS GitHub Actions CI pipeline (`ubuntu-latest`, `windows-latest`, `macos-latest`) + Gitleaks secret scanning
  - Backend M1 foundation modules (`config`, `constants`, `errors`, `logging_setup`, `os_adapter`, `settings`) with unit tests and `FakeOSAdapter`
- **Not yet wired:** End-to-end desktop application (`LLMProvider` / `AgentLoop`, backend WebSocket server, Electron shell, and React chat UI).

---

## Milestone Overview

| Milestone | Status | Spec | Notes |
|---|---|---|---|
| **M0 — Bootstrap** | Completed | [m0-bootstrap.md](docs/milestones/m0-bootstrap.md) | Repo baseline, toolchains, placeholder tests, 3-OS CI (`#1`) |
| **M1 — Core App & Streaming Chat** | In Progress | [m1-core-chat.md](docs/milestones/m1-core-chat.md) | Task 1 merged (`#4`); Tasks 2–8 pending |
| **M2 — Providers, Catalog & Settings** | Planned | — | Depends on M1 (`00-master.md` §8) |
| **M3 — Chat History** | Planned | — | Depends on M1 (`00-master.md` §8) |
| **M4 — MCP, Safety Gate & Shell** | Planned | — | Depends on M1 (`00-master.md` §8) |
| **M5 — Local System Tools** | Planned | — | Depends on M4 (`00-master.md` §8) |
| **M6 — Web & Third-Party Tools** | Planned | — | Depends on M2, M4 (`00-master.md` §8) |
| **M7 — Speech to Text** | Planned | — | Depends on M1, M2 (`00-master.md` §8) |
| **M8 — Text to Speech** | Planned | — | Depends on M1, M2 (`00-master.md` §8) |
| **M9 — Packaging & Installers** | Planned | — | Depends on M1–M8 (`00-master.md` §8) |
| **M10 — Hardening & Release Readiness** | Planned | — | Depends on M9 (`00-master.md` §8) |

---

## Active Milestone Tasks

### M1 — Core App & Streaming Chat (`In Progress`)

- [x] **Task 1:** Backend OS adapter, settings store, and core modules (`#4`)
- [ ] **Task 2:** Backend `LLMProvider` contract, `OpenAICompatProvider`, and fake LLM server
- [ ] **Task 3:** Backend `InMemoryChatStore`, context trimmer, and cancellable `AgentLoop`
- [ ] **Task 4:** Backend FastAPI WebSocket endpoint, auth/Origin hardening, and transport mapping
- [ ] **Task 5:** Backend entrypoint (`python -m jinn`), `stdin`/`stdout` handshake, and Uvicorn runner
- [ ] **Task 6:** UI toolchain, shared modules, and typed WebSocket client
- [ ] **Task 7:** Electron main shell, preload bridge, `app://jinn`, dynamic CSP, and backend launcher
- [ ] **Task 8:** M1 streaming chat UI, minimal API key prompt, and recovery banner
