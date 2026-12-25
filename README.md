<div align="center">

# Jinn

**A local-first desktop AI assistant with explicit safety controls and MCP tools.**

[![CI](https://github.com/vijay-yadav-code/Jinn/actions/workflows/ci.yml/badge.svg)](https://github.com/vijay-yadav-code/Jinn/actions/workflows/ci.yml)
[![License: AGPL-3.0](https://img.shields.io/badge/License-AGPL--3.0-blue.svg)](LICENSE)
[![Platforms](https://img.shields.io/badge/Platforms-Windows%20%7C%20macOS%20%7C%20Linux-lightgrey.svg)](docs/SCOPE.md)

[Why Jinn?](#why-jinn) • [Overview](#overview) • [Safety & Privacy](#safety--privacy) • [Known Limitations](#known-limitations) • [Architecture](#architecture) • [Getting Started](#getting-started) • [Documentation](#documentation) • [Contributing](#contributing) • [License](#license)

</div>

---

> [!NOTE]
> Jinn is under active development and is not ready for end users yet. The project is open to contributors. See [Contributing](#contributing) to get involved.

---

## Why Jinn?

Many desktop assistants either tie your data and model choice to one vendor's cloud, or rely on the AI prompt itself to keep local tools safe. Jinn takes a different approach:

- **Backend-enforced safety:** code, not the model, gates commands, file writes, and outbound actions behind your approval.
- **Local-first privacy:** chat history, tools, and API keys stay on your device. With a cloud provider, your prompts go to that provider. With local Ollama, model calls stay on your machine.
- **Bring your own models:** use your own OpenAI key or local Ollama, with no vendor lock-in.

Jinn is free and open source under [AGPL-3.0](LICENSE), with no subscriptions or accounts. You only pay your chosen cloud provider, or run locally for free.

---

## Overview

**Jinn** is an open-source, cross-platform desktop AI assistant built for everyday laptops. It pairs an **Electron + React** interface with a **Python + FastAPI** backend and **Model Context Protocol (MCP)** tool servers.

Jinn ships with no AI models of its own. You bring your own provider: OpenAI or local Ollama.

- **Streaming chat** with your configured provider.
- **Voice input and output**, with speech models loaded on demand.
- **MCP tools** for shell, files, system info, clipboard, web search, and web fetch, plus third-party tool servers.
- **Local chat history** in SQLite.

For the full feature list and project scope, see [docs/SCOPE.md](docs/SCOPE.md).

---

## Safety & Privacy

Safety in Jinn is enforced by the **backend**, not by the AI model. Each guarantee below links to where it is designed or tested.

- **Explicit user approval:** Shell commands, file writes or deletes, installs, system changes, outbound web tools (`web_fetch`, `web_search`), and all third-party MCP tools need your approval before they run. Only allow-listed local built-in read-only tools run without prompting. See [safety tests](docs/architecture/03-testing.md) and [decision records](docs/adr/).
- **Keychain-only secrets:** API keys are stored only in the native OS keychain. They are never in plain text, config files, logs, or the database, and are never sent back to the UI. See [decision records](docs/adr/). CI also runs secret scanning with Gitleaks ([CI/CD](docs/architecture/02-ci-cd.md)).
- **Locked-down local bridge:** The UI talks to the backend only over a localhost WebSocket, protected by a per-session random token and `Origin` checks. See [architecture](docs/architecture/00-master.md).
- **Untrusted external data:** Content from web pages, files, and tool results is untrusted. Even if a prompt injection fools the model, risky actions still need your approval, because the approval gate lives in backend code. Web fetch also blocks local and private network addresses. See [safety tests](docs/architecture/03-testing.md).
- **Local-first execution:** Tools that touch your machine run locally, and chat history stays on your device.

---

## Known Limitations

Being clear about limits is part of being safe. Today:

- **Early stage:** Jinn is under active development and is not ready for end users.
- **Action classification matters:** The approval gate depends on how the backend labels each action as read-only or risky. A wrong label is a security bug. Please report it.
- **Approval needs your attention:** Jinn shows you what will run, but it cannot stop you from approving something harmful.
- **Cloud providers see your prompts:** If you use a cloud provider, your prompts and the tool results sent to the model go to that provider.
- **Third-party MCP servers are code you choose to run:** Only add servers you trust.

---

## Architecture

Jinn separates the desktop UI, backend agent loop, safety gate, MCP tool servers, storage, and OS-specific adapters behind explicit interfaces. Every tool call passes through the safety gate in the backend, and risky actions wait for your approval in the UI.

```mermaid
flowchart LR
    UI["Desktop UI (Electron + React)"] <-->|"localhost WebSocket (token + Origin)"| BE["Backend Agent (Python + FastAPI)"]
    BE -->|"tool call"| SG["Safety Gate (Backend Approval)"]
    SG -.->|"approval request"| UI
    SG -->|"MCP stdio"| MCP["MCP Tool Servers"]
    BE <-->|"LLMProvider"| LLM["LLM (OpenAI / Ollama)"]
    BE <-->|"local state"| Store["SQLite & OS Keychain"]
```

- **Desktop UI:** Electron + React + TypeScript (Vite, Tailwind CSS, managed with `pnpm`)
- **Backend & Agent:** Python + FastAPI (`openai` SDK, managed with `uv`)
- **Tool Protocol:** Official MCP Python SDK over `stdio`
- **Storage & Secrets:** SQLite (plain SQL) + OS keychain via `keyring`
- **Speech & Audio:** `sounddevice`, `faster-whisper`, and `kokoro-onnx`
- **Quality & CI:** Prettier, ESLint, TypeScript, Vitest, React Testing Library, Ruff, pyright, pytest, and GitHub Actions with Gitleaks

For the full system design and decision records, see [docs/architecture/00-master.md](docs/architecture/00-master.md) and [docs/adr/](docs/adr/).

---

## Getting Started

Requires **Git**, **Node.js 24** (`ui/.nvmrc`), **pnpm**, and **uv** (manages Python `3.12`).

Fork the repo, then clone your fork:

```bash
git clone https://github.com/<your-username>/Jinn.git
cd Jinn
```

Inside `ui/`:

```bash
pnpm install --frozen-lockfile
pnpm run test
```

Inside `backend/`:

```bash
uv sync --locked
uv run pytest
```

The app does not run end-to-end yet. For now, the commands above run the test suites.

<!-- TODO: when a dev command exists (for example `pnpm run dev`), add it here. -->

For full setup details, lockfile rules, and format, lint, and type-check commands, see **[CONTRIBUTING.md](CONTRIBUTING.md)**.

---

## Documentation

| Document | What it covers |
| --- | --- |
| [CONTRIBUTING.md](CONTRIBUTING.md) | Contributor setup, check commands, coding standards, and Git/PR workflow |
| [STATUS.md](STATUS.md) | Live milestone and task progress |
| [docs/SCOPE.md](docs/SCOPE.md) | Product scope, features, and safety guarantees |
| [docs/architecture/00-master.md](docs/architecture/00-master.md) | System overview, pluggable interfaces, structure rules, and delivery roadmap |
| [docs/architecture/02-ci-cd.md](docs/architecture/02-ci-cd.md) | Three-OS CI pipeline and secret scanning |
| [docs/architecture/03-testing.md](docs/architecture/03-testing.md) | Test strategy, fakes, and safety tests |
| [docs/architecture/04-conventions.md](docs/architecture/04-conventions.md) | Coding conventions, naming, typing, and error handling |
| [docs/milestones/](docs/milestones/) | Milestone scopes split into issue-ready tasks |
| [AGENTS.md](AGENTS.md) | Rules for AI coding assistants |

---

## Contributing

Contributions are welcome, from new features and bug fixes to tests and documentation improvements.

- **Start with the scope:** Read [docs/SCOPE.md](docs/SCOPE.md).
- **Follow the contributor guide:** See [CONTRIBUTING.md](CONTRIBUTING.md) for local setup, check commands, and the branch, commit, and PR workflow, plus [docs/architecture/04-conventions.md](docs/architecture/04-conventions.md) for coding standards.
- **Open a pull request:** Make sure all `ui/` and `backend/` checks pass locally, then open a pull request against `main`.

---

## License

Jinn is open source under the **GNU Affero General Public License v3.0 (AGPL-3.0)**. See [LICENSE](LICENSE).
