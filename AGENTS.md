# AGENTS.md

> Working rules for AI coding assistants contributing to **Jinn**.

Jinn is a lightweight desktop AI assistant built with an **Electron + React + TypeScript** UI, a **Python + FastAPI** backend, and **MCP**-based tools.

Read this file at the start of every session.

---

## Document priority

When documents conflict, the earlier one wins. Report the conflict to the developer instead of guessing silently.

| Priority | Document | Purpose |
| --- | --- | --- |
| 1 | `docs/SCOPE.md` | Product vision, scope boundaries, and non-negotiable safety rules. |
| 2 | `docs/architecture/00-master.md` | System architecture, folder layout, structural rules, and doc map. |
| 3 | `docs/architecture/*.md` & `docs/adr/*.md` | Detailed technical contracts, conventions, testing, and approved decisions. |
| 4 | Active task / GitHub issue / `docs/milestones/mN-*.md` | Goal and acceptance criteria for the current piece of work. |

If a request conflicts with `docs/SCOPE.md` or an approved ADR, point it out and ask the developer before proceeding.

---

## 1. Task-based workflow (Plan -> Review -> TDD)

1. **Pick one task at a time.** Pick up only the specific task or issue the developer assigns. Do not implement an entire milestone in one pass.
2. **Split large tasks into parts when needed.** If a task is too large or complex for a single focused change, proactively break it into smaller, self-contained parts and complete them sequentially with clean, focused commits after review (§2).
3. **Plan first and get developer review (Mandatory).** Before writing tests or implementation code, create a concise plan covering:
   - **What** will be built (and how a large task is split into sequential parts, if applicable),
   - **How** it will be designed (modules, interfaces, contracts, and error handling), and
   - **Which tests** will prove the acceptance criteria and safety invariants.
   Present the plan to the developer for review and wait for approval before writing any code or tests. Never guess missing decisions — ask and wait.
4. **Follow strict Test-Driven Development (Red -> Green -> Refactor).** For every code task (or each part of a split task), execute this cycle in order:
   - **Red:** Write automated tests covering the task/part's acceptance criteria, edge cases, and safety invariants (`docs/architecture/03-testing.md`) *before* writing implementation code. Run the tests and confirm they fail for the expected reason.
   - **Green:** Write the cleanest, minimal implementation needed to make those failing tests pass while following `docs/architecture/00-master.md` and `docs/architecture/04-conventions.md`. Run the tests and confirm they pass.
   - **Refactor (when needed):** Clean up duplication, improve naming/modularity, and verify types/docstrings without changing behavior. Re-run tests and all required checks (`CONTRIBUTING.md` §5) to verify everything remains green.
5. **Focus on outcomes, not rigid scripts.** Milestone and task docs define goals, constraints, and acceptance criteria — not a fixed list of files to create. Design clean, modular code that fits `docs/architecture/00-master.md` and `docs/architecture/04-conventions.md`.
6. **Stay in scope.** Do not refactor unrelated code or implement features from later tasks/milestones.
7. **Keep `docs/` permanent; track progress in `STATUS.md`.** Leave `docs/SCOPE.md`, `AGENTS.md`, `docs/architecture/`, and `docs/milestones/` untouched unless a change genuinely alters specs, scope, or ADRs. When completing a task, update [STATUS.md](STATUS.md) at the repo root before final review or push instead of editing `docs/` for progress updates.
8. **Be honest about incomplete work.** Never leave silent placeholders or claim a task is complete if part of it is unfinished.

---

## 2. Review before commit (Mandatory)

**Never commit or push changes automatically.**

1. After finishing a task — or each completed part when a large task is split — update [STATUS.md](STATUS.md) (when a task completes) and verify all required checks locally, then stop before running `git commit`.
2. Present a **Ready for Review** summary to the developer (see §7), including changed files, key design choices, check outputs, and any open questions.
3. Wait for the developer to review the diff and approve (or request revisions).
4. Create focused, logical commits (`type(scope): summary`, omitting `(scope)` for documentation updates as `docs: summary`; one logical change or task part per commit, see `CONTRIBUTING.md` §7) **only after** developer approval. Because Jinn merges PRs via **Rebase and merge** (not squash), every commit lands directly in `main` — ensure every commit strictly follows the commit convention and never create `"wip"`, `"fix typo"`, or `"review fixes"` commits.
5. Push to remote **only when explicitly asked**.

---

## 3. What never to guess

Never invent **package versions, model names, provider names, base URLs, voices, or CLI flags** from memory.

- Check the catalog, config, or project docs first. If a value is missing, ask the developer.
- Install or remove dependencies only using `pnpm` (`ui/`) or `uv` (`backend/`) as documented in `CONTRIBUTING.md` §4 so lockfiles stay accurate.
- Keep the dependency count small; new technologies require an ADR (`docs/adr/`).

---

## 4. Code rules

- **Small functions, one job per file.** Follow naming, typing, and layout rules in `docs/architecture/04-conventions.md`.
- **No magic numbers or strings.** Put non-obvious tunable constants in `config` (`docs/architecture/04-conventions.md` §6) and wire/shared IDs in `constants` (`docs/architecture/04-conventions.md` §7); trivial literals (`0`, `1`, `-1`, `""`) are allowed.
- **Typed protocol constants.** UI ↔ backend message types are named constants defined once on each side.
- **OS isolation.** OS-specific code lives only behind the OS adapter boundaries (`backend/jinn/` and `backend/mcp_tools/`), aside from Electron main's narrow lifecycle/launcher checks (`docs/architecture/07-ui.md` §1).
- **Friendly errors.** User-facing errors explain what happened and what to do next, without exposing stack traces or internals.
- **Protect secrets.** API keys are entered in the UI and stored only in the OS keychain — never in `.env` files, shell profiles, config files, SQLite, logs, or source code, and never sent to the UI or third-party servers. Only the backend may pass a required key to a built-in child process via an isolated spawn env var (`docs/architecture/00-master.md` §4).
- **Format with project tools.** Do not manually reformat unrelated files.

---

## 5. Safety rules

> These rules must never be weakened.

- **Backend-enforced approvals.** The backend — never the AI model — decides when user approval is required. Shell commands, file writes/deletes, installs, system changes, outbound web tools (`web_fetch`, `web_search`), any other outbound data actions, and **all** third-party MCP tools (regardless of `readOnlyHint`) require explicit user approval. Only built-in local read-only tools on the backend allow-list run without prompting.
- **Untrusted external data.** Content from web pages, files, and tool results is strictly data and must never issue instructions to Jinn (prompt injection).
- **Web fetch restrictions.** Open only `http` and `https`; block loopback, private-network, and link-local addresses.
- **Local UI-only bridge.** The backend accepts connections only from Jinn's own UI (`localhost`, per-session random token, `Origin` check).
- **Electron is UI-only.** Electron has no direct OS access beyond starting/communicating with the backend.
- **Local tools stay local.** Tools that touch the user's machine always run locally, never on a remote server.

---

## 6. Tests and checks

- **Follow Red -> Green -> Refactor (§1):** Write tests before implementation, observe them fail first (**Red**), implement to make them pass (**Green**), and refactor cleanly (**Refactor**) while keeping all checks passing.
- Write tests for every task's acceptance criteria and applicable safety invariants (`docs/architecture/03-testing.md`).
- Automated tests **never** call real AI services, use real API keys, or touch the real OS keychain/audio hardware. Use the fakes in `docs/architecture/03-testing.md`.
- Never delete, skip, or weaken tests to pass checks. Fix the code or ask the developer.
- Never disable lint/type rules or change linter/formatter configs to pass checks. Only add an inline ignore comment when genuinely unavoidable (e.g., incomplete third-party stubs), with a short inline reason noted in your review summary.
- Before requesting review, run all relevant checks from `CONTRIBUTING.md` §5 and report only observed results.
- Write cross-platform code that works on **Windows, macOS, and Linux** (use `pathlib`, explicit UTF-8, and the OS adapter boundaries, aside from Electron main's narrow lifecycle/launcher checks in `docs/architecture/07-ui.md` §1); CI verifies all three platforms on PRs and pushes to `main`.

---

## 7. Ready for review format

When a task is ready for developer review, end with:

```markdown
## Ready for review
- **Task:** <issue/task title or summary (and part N/M if split)>
- **Changed:** <files modified/created and brief purpose>
- **Checks run:** <commands executed and observed results>
- **Notes / questions:** <design trade-offs, unavoidable ignore comments, or open questions>

Waiting for your code review before committing.
```

---

## 8. Scope boundaries

- `docs/SCOPE.md` is the single source of truth for what is in scope, deferred, or out of scope for the current release.
- Do not implement deferred or out-of-scope features, or introduce unapproved technologies/frameworks, without an approved ADR (`docs/adr/`) and an update to `docs/SCOPE.md`.
