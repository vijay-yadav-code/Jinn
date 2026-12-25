# M1 — Core App & Streaming Chat

> **Progress:** Tracked in [STATUS.md](../../STATUS.md)

## Goal & References

Deliver a working end-to-end desktop application skeleton: an Electron window connected to the Python FastAPI backend over an authenticated localhost WebSocket, storing an API key safely in the OS keychain and streaming text chat responses through the `LLMProvider` interface (configured via `settings.json` or test fakes until M2 adds provider/model UI).

- **References:** `docs/architecture/00-master.md`, `docs/architecture/01-repo-setup.md`, `docs/architecture/03-testing.md`, `docs/architecture/04-conventions.md`, `docs/architecture/05-protocol.md`, `docs/architecture/06-backend-agent.md`, `docs/architecture/07-ui.md`, `docs/architecture/12-storage.md`, `docs/architecture/13-os-adapter.md`

---

## Out of Scope

- Bundled provider catalog UI, Ollama setup flow, and full Settings screen (M2).
- SQLite chat history persistence, chat list sidebar, and delete (M3).
- MCP client, safety approval gate, and tool servers (M4–M6).
- Speech-to-text and text-to-speech (M7–M8).

---

## Tasks

### Task 1: Backend OS adapter, settings store, and core modules

**Goal:** Build the backend's `config`, `constants`, `errors`, `OSAdapter` (keychain + cross-platform app-data path), `SettingsStore` (`settings.json`), and `stderr` + rotating technical logging foundation.

**Done when:**
- `OSAdapter` saves, reads, and deletes API keys via `keyring`, resolves cross-platform app-data paths using `pathlib`, and provides child-process orphan prevention (Windows Job Object `KILL_ON_JOB_CLOSE` / POSIX cleanup) (`13-os-adapter.md`).
- `SettingsStore` reads and atomically writes validated `settings.json` without ever storing secrets (`12-storage.md`).
- Technical logging writes only to `stderr` (never `stdout`) and rotating log files, and never logs API keys or user message text (`04-conventions.md` §9).
- Static AST check across `backend/` production modules confirms platform-specific calls (`sys.platform`, `platform.system()`, `os.name`, `ctypes.windll`, etc.) appear only inside `OSAdapter` (`03-testing.md` §5 & §7).
- Unit tests using `FakeOSAdapter` and `tmp_path` pass, including scripted keychain failure cases returning friendly errors.

### Task 2: Backend `LLMProvider` contract, `OpenAICompatProvider`, and fake LLM server

**Goal:** Implement the provider-agnostic `LLMProvider` dataclass contract, `OpenAICompatProvider` using `AsyncOpenAI`, and the FastAPI fake LLM server + `FakeProvider` contract test suite.

**Depends on:** Task 1

**Done when:**
- `LLMProvider` defines normalized immutable dataclasses (`Message`, `ToolSpec`, `ToolCall` with optional `raw_arguments_error`, `TextDeltaEvent`, `ToolCallEvent`, `DoneEvent(finish_reason: ProviderFinishReason)`) without leaking OpenAI shapes (`06-backend-agent.md` §2).
- `OpenAICompatProvider` configures `AsyncOpenAI` with `max_retries=0` and granular `httpx.Timeout` (short `connect`, generous `read` covering cold-start load, no total timeout), reads `base_url`/optional key from settings + `OSAdapter` (including M1 `"openai"`/`"ollama"` defaults, `KEY_MISSING`, and `MODEL_NOT_FOUND` on unset `active_model`), and exposes clean stream + client cleanup (`aclose()`) (`06-backend-agent.md` §3).
- Tool-call normalization handles indexed fragments, empty `""` arguments → `{}`, unique fallback IDs, malformed JSON → `arguments={}` + `raw_arguments_error`, `"stop"` with tool calls and legacy `"function_call"` → `"tool_calls"`, and `"content_filter"` / unknown / missing `finish_reason` → `PROVIDER_ERROR` (`06-backend-agent.md` §3).
- Errors map strictly by SDK exception class and `error.code` (`APITimeoutError` caught before `APIConnectionError`, covering 400 `CONTEXT_TOO_LONG`/`INVALID_REQUEST`, 401 `PROVIDER_AUTH_FAILED`, 403 `ACCESS_DENIED`, 404 `MODEL_NOT_FOUND`, 429 `QUOTA_EXCEEDED`/`RATE_LIMITED`, `PROVIDER_TIMEOUT`, `PROVIDER_UNREACHABLE`, and 5xx/stream `PROVIDER_ERROR`), logging only safe metadata without `str(exc)` (`06-backend-agent.md` §3).
- A FastAPI fake LLM server on `127.0.0.1` and `FakeProvider` (`backend/tests/fakes/`) run a shared parameterized `LLMProvider` contract suite on both `FakeProvider` and `OpenAICompatProvider`, plus tests for slow cold-start first token & long active streams within `read` timeout, `PROVIDER_TIMEOUT`, tool-call quirks, stream cancellation, and every mapped provider error code (`06-backend-agent.md` §5).

### Task 3: Backend `InMemoryChatStore`, context trimmer, and cancellable `AgentLoop`

**Goal:** Build conversation state (`InMemoryChatStore`), token-budget history trimming, and the protocol-agnostic, cancellable `AgentLoop` behind `ToolExecutor` and `AgentEventSink` seams.

**Depends on:** Task 2

**Done when:**
- `InMemoryChatStore` stores turns keyed by `DEFAULT_CHAT_ID` (`"default"`), prepends `DEFAULT_SYSTEM_PROMPT`, and trims middle history to `context_window` / `FALLBACK_CONTEXT_WINDOW_TOKENS` using `characters / 4` + `MESSAGE_OVERHEAD_TOKENS` + `CONTEXT_REPLY_MARGIN_TOKENS` with `max(0, window - margin)` (zero tokenizer dependency), never dropping `system` or the latest `user` message or splitting `tool_calls` from `tool` responses (`06-backend-agent.md` §4).
- `AgentLoop` runs inside a cancellable `asyncio.Task` up to `MAX_AGENT_ITERATIONS` (`AgentFailed(MAX_ITERATIONS_REACHED)`), emits domain events (`AgentTextDelta`, `AgentCompleted`, `AgentFailed`) via `AgentEventSink` without protocol strings or SDK imports, and delegates tools strictly through `ToolExecutor.execute(call)` (zero direct MCP or approval logic, enforcing 1:1 `ToolCall` → `tool` `Message` integrity) (`06-backend-agent.md` §4).
- Turn retention policies keep `"completed"`, `"truncated"` (text-only, discarding partial tool calls), and `"cancelled"` (triggering `user` prompt, completed 1:1 tool pairs, partial text or `"[Cancelled by user]"`, and `"Tool call cancelled by user."` for interrupted tool calls) in LLM history, while `"failed"` turns stay display-only and excluded from subsequent LLM history (`06-backend-agent.md` §4, `12-storage.md` §4).
- Unit/component tests using `FakeProvider`, `FakeEventSink`, and `FakeToolExecutor` verify streaming deltas, `MAX_ITERATIONS_REACHED`, cancellation & mid-stream error policies, trimmer invariants, and 1:1 tool-pair integrity (`06-backend-agent.md` §5).

### Task 4: Backend FastAPI WebSocket endpoint, auth/Origin hardening, and transport mapping

**Goal:** Implement the hardened FastAPI `/ws` endpoint, Pydantic v2 wire models, key management handlers, concurrency/cancellation controls, and `AgentEvent` → WebSocket mapping.

**Depends on:** Task 3

**Done when:**
- FastAPI disables `/docs`, `/redoc`, `/openapi.json`, and `access_log`; `/ws` refuses missing/`null` or non-exact `Origin` headers before `accept()` with HTTP 403, and closes with `1008` (no JSON `error` frame) on non-`auth` first frames, invalid/missing tokens (`secrets.compare_digest` on UTF-8 bytes), or `AUTH_TIMEOUT_SECONDS` timeout (`05-protocol.md` §2).
- Enforces single active WebSocket (closing stale previous socket with code `1000` and cancelling its run) and single active chat run (`BUSY` on concurrent `chat.send`), cancels active runs via `chat.cancel` or disconnect (ignoring inactive `chat.cancel` as a no-op), validates/serializes all WS frames via canonical Pydantic models (`INVALID_MESSAGE` on empty/whitespace `request_id` or `chat.send.content`), and maps `AgentTextDelta` → `chat.delta`, `AgentCompleted` → `chat.done`, and `AgentFailed` → `error` (without emitting `chat.done` mid-stream) (`05-protocol.md` §3–§6).
- `key.save` stores keys only in `OSAdapter` and replies with `key.status` (`is_saved: true`) or `error` correlated by `request_id`; `key.status_get` returns `is_saved` boolean only; saving a key takes effect immediately on the next `chat.send` without restarting the backend (resolving current settings/key, mapping `StorageError` → `STORAGE_ERROR`, and calling `aclose()` on replaced/finished clients per `06-backend-agent.md` §3).
- Protocol, parity, and safety tests verify `Origin`/HTTP 403 and `auth`/`1008` rejection (including non-ASCII tokens), stale socket `1000`, `BUSY`, `chat.cancel` + inactive no-op, mid-stream disconnect, `key.save` enabling subsequent `chat.send` without restart, `STORAGE_ERROR`, WS protocol-parity checks (with sync-warning comments on wire constants/schemas per `05-protocol.md` §3), and zero API key, session token, or `str(exc)` leaks in logs, `settings.json`, or WebSocket frames (`03-testing.md` §7).

### Task 5: Backend entrypoint (`python -m jinn`), `stdin`/`stdout` handshake, and Uvicorn runner

**Goal:** Wire the `python -m jinn` process entrypoint with `sys.stdout` isolation, `stdin` token & `dev_origin` validation, crash-watch daemon thread, pre-bound `127.0.0.1:0` listening socket, and Uvicorn `stderr` logging.

**Depends on:** Task 4

**Done when:**
- Entrypoint redirects `sys.stdout` to `sys.stderr` before initializing libraries (saving the original `stdout` handle exclusively for readiness output), reads and validates `stdin` line 1 (`token` and optional `dev_origin` scheme/host/port/no-path rules — exiting non-zero with a safe `stderr` message and empty `stdout` on missing/EOF/malformed/invalid input), watches `stdin` on a dedicated daemon thread (`call_soon_threadsafe` on EOF) to shut down cleanly and terminate child processes (`13-os-adapter.md` §3), binds and calls `listen()` on `127.0.0.1:0`, and emits `{"port": ...}` to the saved `stdout` handle only after startup completes — with Uvicorn `log_config` strictly on `stderr` (`05-protocol.md` §1).
- Subprocess startup and lifecycle tests verify `127.0.0.1`-only bind, `sys.stdout` redirect protection against stray `print()`, non-zero exit with empty `stdout` on missing/invalid `stdin` line 1 (invalid `token` and `dev_origin`), and clean `stdin`-EOF shutdown (`03-testing.md` §7).

### Task 6: UI toolchain, shared modules, and typed WebSocket client

**Goal:** Set up the UI React/Vite/Tailwind/Electron toolchain, pure-TypeScript shared modules (`config`, `constants`, `errors`), and typed WebSocket client with independent protocol-parity tests.

**Depends on:** Task 1

**Done when:**
- `ui/` installs and configures Electron, React, TypeScript, Vite, Tailwind CSS, `@testing-library/react`, and `jsdom` (updating `tsconfig.json` and `eslint.config.mjs`) (`00-master.md` §3, `07-ui.md` §2).
- `ui/src/config.ts`, `ui/src/constants.ts` (including M1 default `"openai"` provider ID and sync-warning comment), and `ui/src/errors.ts` are pure TypeScript with zero React, DOM, or Electron imports (`07-ui.md` §2).
- Typed UI WebSocket client sends `auth` as the first frame, awaits `auth.ok`, correlates `request_id` responses, and translates disconnect/parse failures to friendly fallback messages (`07-ui.md` §2–§3).
- Vitest tests using a fake backend connection (`ui/tests/fakes/`) verify UI WS protocol parity (message types, error codes, `RunOutcome` values, and payload shapes matching `05-protocol.md`, with sync-warning comments on wire constants/schemas) and WebSocket client auth/message parsing/error handling (`03-testing.md` §7, `07-ui.md` §4).

### Task 7: Electron main shell, preload bridge, `app://jinn`, dynamic CSP, and backend launcher

**Goal:** Build Electron `main.ts` and `preload.ts` to manage backend process lifecycle over `stdin`/`stdout`/`stderr`, serve `app://jinn`, and enforce CSP and sandbox boundaries.

**Depends on:** Task 5, Task 6

**Done when:**
- Electron main (`ui/electron/main.ts`) spawns the Python backend (`uv run` executing `python -m jinn` locally), writes the random session token (and optional `dev_origin` only when loading from Vite) to `stdin` while keeping `stdin` open, continuously drains both `stdout` and `stderr`, reads `{"port": ...}` within `BACKEND_STARTUP_TIMEOUT_SECONDS`, handles startup timeout, non-JSON/invalid `stdout`, spawn/early exit, and unexpected mid-session exit cleanly with friendly errors, and terminates the backend cleanly on quit (`05-protocol.md` §1.6, `07-ui.md` §1).
- Registers `"app"` via `protocol.registerSchemesAsPrivileged` (`standard: true`, `secure: true`, `supportFetchAPI: true`) before `app.whenReady()`, loads Vite dev server when Vite URL is active or built `ui/dist/` files via `app://jinn` (never `file://`), injects dynamic strict CSP on `app://jinn` (`webRequest.onHeadersReceived`, `connect-src ws://127.0.0.1:<port>`) while keeping Vite HMR working in dev mode, enables `contextIsolation: true`, `nodeIntegration: false`, `sandbox: true`, and exposes `{ port, token }`, lifecycle status, and `restartBackend()` strictly in memory via `ui/electron/preload.ts` (`07-ui.md` §1).
- Vitest unit tests verify Electron main launcher behavior against a fake child process in `ui/tests/fakes/` (`stdin` token handoff never via `argv`/`env`, `stdout`/`stderr` draining, readiness timeout, invalid `stdout`, early/mid-session exit, quit cleanup, and `restartBackend()`) (`03-testing.md` §7).
- Manual check confirms a local built Electron run (`vite build` served via `app://jinn`, without requiring M9 packaging) connects and authenticates over the backend WebSocket (`Origin: app://jinn`, not `"null"`) (`03-testing.md` §7, `07-ui.md` §4).

### Task 8: M1 streaming chat UI, minimal API key prompt, and recovery banner

**Goal:** Build the M1 React UI for minimal non-blocking API key entry, safe streaming text chat, and backend error/restart recovery.

**Depends on:** Task 7

**Done when:**
- When no API key is saved, the UI shows a non-blocking prompt for the key (without blocking chat for local key-free providers like Ollama configured in `settings.json`), sends `key.save` with the M1 default provider constant (`"openai"`), and shows `"Saved"` once confirmed — never storing or re-displaying the raw key (`07-ui.md` §3).
- Submitting a message sends `chat.send`, disables concurrent sends while streaming, provides a Stop button sending `chat.cancel`, renders incremental `chat.delta` tokens safely as React text (no `dangerouslySetInnerHTML` or raw HTML injection), finalizes on `chat.done` (`completed`/`truncated`/`cancelled`, keeping cancelled partial text visible), and on mid-stream `error` keeps partial text visible marked incomplete alongside the friendly error banner (`07-ui.md` §3).
- If backend startup fails or the backend exits unexpectedly mid-session, the UI clears active loading/streaming state (preserving partial assistant text marked incomplete), shows a friendly error banner, and provides a **Restart backend** button calling `restartBackend()` to reconnect cleanly (`07-ui.md` §3).
- Component tests with `@testing-library/react` and `jsdom` verify key-saved state, streaming message updates, stop/cancel flow, safe text rendering, error rendering, and backend startup/mid-session failure + **Restart backend** recovery against the fake backend connection (`03-testing.md` §7).
