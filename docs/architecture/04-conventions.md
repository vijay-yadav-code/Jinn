# Coding Conventions — Jinn

> This document defines **how code is written in Jinn**: naming, modularity, typing, docstrings, config constants, message constants, friendly errors, and logging.
>
> - **What Jinn does** (product scope and safety invariants): `docs/SCOPE.md`
> - **How Jinn is built**: `docs/architecture/00-master.md`
> - **Formatting & check commands**: `CONTRIBUTING.md` §5
> - **Rules for AI coding assistants**: `AGENTS.md`

---

## 1. Core principles

1. **Simple beats clever.** Write plain, readable code that is easy to maintain.
2. **Small functions, single responsibility.** One clear job per function and per file.
3. **Self-documenting names.** Readers should understand intent from names before reading comments.
4. **Explicit dependencies.** Pass dependencies in — avoid hidden global state.
5. **Errors are for people.** Users see friendly guidance; logs capture safe technical context.

---

## 2. Naming

| Element | Python | TypeScript |
|---|---|---|
| Files | `snake_case.py` | React components: `PascalCase.tsx`. Hooks: `useName.ts`. Other modules: `camelCase.ts`. |
| Folders | `snake_case` | `kebab-case` |
| Functions & variables | `snake_case` | `camelCase` |
| Classes, types, interfaces, components | `PascalCase` | `PascalCase` |
| Constants | `UPPER_SNAKE_CASE` | `UPPER_SNAKE_CASE` |
| File-private helpers | `_leading_underscore` | Not exported |
| Test files | `03-testing.md` §2 | `03-testing.md` §2 |

Rules:

- Names state what a thing is or does (`load_catalog`, not `process` or `handle_data`).
- Booleans start with `is`, `has`, `can`, or `should` (`is_listening` / `isListening`).
- Numeric values with units include the unit (`timeout_seconds`, `max_bytes`).
- Avoid abbreviations except standard domain terms: `id`, `url`, `api`, `llm`, `stt`, `tts`, `mcp`, `ui`, `db`, `os`, `ws`, `env`, `stdio`, `args`, `app`.
- Use glossary terms from `docs/SCOPE.md` (`tool server`, `catalog`, `backend`).
- Never name a file or folder `utils`, `helpers`, `common`, `misc`, `manager`, or `data`. Name it after its job.

---

## 3. Size, modularity, and cross-platform habits

- Keep functions small and single-purpose with shallow nesting. Do not split code arbitrarily — every extracted helper needs a meaningful name.
- Group related parameters into a typed object rather than passing long argument lists.
- Keep dependencies unidirectional (no circular imports). Core logic depends on interfaces (`00-master.md` §4 Rule 3).
- Inject dependencies via constructors or parameters so tests can swap in fakes (`03-testing.md` §4).
- Keep OS-specific code inside `OSAdapter` (`00-master.md` §4 Rule 4, aside from Electron main's narrow lifecycle/launcher boundary in `07-ui.md` §1).

### Cross-platform rules

- Build paths with `pathlib` — never concatenate `/` or `\`.
- Open text files with explicit `encoding="utf-8"`.
- Launch child processes with an **argument list**, never a shell command string (the only exception is the built-in shell tool after user approval, per `11-safety.md`).
- Write plain SQL using parameterized placeholders — never string-format values into SQL.

---

## 4. Types

- **Python:** Type hints on every parameter and return value; `pyright` must pass cleanly. Avoid `Any` unless genuinely unavoidable (document why inline).
- **TypeScript:** Strict mode enabled; no `any`.
- **Avoid ignore comments** (`# type: ignore`, `# noqa`, `// @ts-ignore`, `// @ts-expect-error`, `// eslint-disable`). Fix the code first. Only add one when strictly unavoidable (e.g., incomplete third-party stubs), with an inline comment explaining why, and mention it in your review summary.
- **Validate external data at the boundary:** WebSocket payloads, settings files, catalog files, LLM responses, and tool outputs must be parsed into declared types before use.

---

## 5. Docstrings and comments

- **Python:** Every module, public class, and public function has a docstring whose first line is a complete sentence ending in a period. Add parameter/return details when non-obvious.
- **TypeScript:** Every exported function, type, and component has a concise `/** ... */` JSDoc comment.
- Comments explain **why**, not **what**.
- Write comments in English.
- No commented-out code.
- No `TODO` or `FIXME` in committed code; track unfinished work in issues/tasks instead.

---

## 6. Configuration and constants

Each project (`backend/` and `ui/`) maintains one dedicated config module (paths defined in `06-backend-agent.md` and `07-ui.md`).

### Where values live

| Storage | Purpose | Managed by |
|---|---|---|
| **Config module** | Developer-tuned constants shared across users (timeouts, idle unload intervals, chunk sizes, limits) | Codebase |
| **Settings file** | User preferences (chosen providers, models, optional base URL overrides, speak toggle, memory mode) | User via Settings |
| **Catalog file** | Curated supported providers and models (`08-ai-sources-catalog.md`) | Bundled data |
| **OS keychain** | API keys only | User via Settings |

### Rules

- **No magic numbers or magic strings.** Put non-obvious constants in the config module with descriptive names (e.g. `IDLE_UNLOAD_SECONDS`). Trivial literals like `0`, `1`, `-1`, and `""` are fine.
- Tuning/config constants live in code, not `.env` files or environment variables.
- **Pass config values in** rather than importing globals deep inside functions, so tests can supply short timeouts (`03-testing.md` §6).
- Never invent provider defaults, model IDs, voices, or versions from memory — read them from the catalog or project docs (`AGENTS.md` §3).

---

## 7. Typed message constants

Per `00-master.md` §4 Rule 7:

- Every UI ↔ backend message type is a **named constant**, defined once on each side in a dedicated constants module.
- Never scatter raw message type strings across code or tests (the only exception is the protocol-parity tests in `03-testing.md` §7).
- Because `ui/` and `backend/` are independent projects, place a clear sync-warning comment at the top of both the Python and TypeScript wire-constant/schema modules reminding contributors that any wire-value or schema edit must also update the other side and `05-protocol.md` (otherwise isolated unit tests still pass while runtime communication breaks).
- Apply the same rule to shared setting keys, keychain item names, and error codes.
- Exact message naming and wire format are defined in `05-protocol.md`; module paths live in `06-backend-agent.md` and `07-ui.md`.

---

## 8. Friendly errors

Every user-facing error states two things: **what happened** in plain language, and **what to do next**.

| Good | Bad |
|---|---|
| `"Jinn could not reach Ollama. Start Ollama and try again."` | `ConnectionError: [Errno 111] Connection refused` |
| `"The API key was not accepted. Check the key in Settings."` | `401 Unauthorized` |

Rules:

- Never expose stack traces, exception class names, local file paths, raw upstream payloads, or secrets to the UI.
- Define error codes as named constants (§7) and map them to user-friendly messages in one errors module per side.
- Raise specific, named exception types (never bare `Exception`).
- Never swallow errors silently (`except:` or `except Exception: pass`). Either handle cleanly, or log safe technical context (§9) and return a friendly error.

---

## 9. Logging

- **Backend:** Standard library `logging` (`logger = logging.getLogger(__name__)`). Never use `print`.
- **UI:** No `console.log` in committed code. Use `console.warn` and `console.error` only for genuine unexpected errors.

| Level | When to use |
|---|---|
| `DEBUG` | Developer diagnostic details (off by default) |
| `INFO` | Normal lifecycle events (startup, chat saved, tool invoked by name) |
| `WARNING` | Recoverable issues |
| `ERROR` | User-visible failures |

### Never log

- API keys, credentials, or WebSocket session tokens.
- Auth headers, raw AI provider request/response bodies, or raw upstream exception messages (`str(exc)`).
- User chat text, file contents, web page contents, clipboard contents, or voice transcripts.

Log IDs, counts, byte sizes, tool names, and durations instead.

### Action log vs technical log

The **action log** is a user-facing, readable audit trail of actions Jinn performed (`docs/SCOPE.md` §8, `11-safety.md`). Keep it separate from the technical application log.

Technical logs write strictly to `sys.stderr` (never `sys.stdout`, which is reserved for the startup readiness JSON in `05-protocol.md` §1) and to rotating log files inside the OS app-data directory (`OSAdapter`), as specified in `12-storage.md`.

---

## 10. Checklist before requesting code review

Verify before running final checks (`CONTRIBUTING.md` §5):

- [ ] No magic numbers or magic strings.
- [ ] No raw message-type string literals.
- [ ] Complete type annotations (Python + TypeScript) and docstrings/JSDoc comments.
- [ ] Single-responsibility functions and files; no generic names (`utils`, `helpers`, `common`, `misc`, `manager`, `data`).
- [ ] No `print` or `console.log`.
- [ ] No unexplained ignore comments, `TODO`s, or commented-out code.
- [ ] User-facing errors explain what happened and what to do next.
- [ ] Zero secrets, chat content, or file content in log calls.
- [ ] No OS-specific calls outside `OSAdapter` (except Electron main lifecycle/launcher conventions per `07-ui.md` §1).
