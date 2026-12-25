# WebSocket Protocol — Jinn

> This document defines the **local communication contract between UI and backend**: startup handshake, crash-safe process lifecycle, Origin validation, first-frame authentication, message envelope, typed constants, and error format.
>
> - **Related:** `docs/architecture/00-master.md` §4, `docs/architecture/04-conventions.md` §7–§8

---

## 1. Startup, port binding, and lifecycle handshake

The UI (Electron main process) spawns the Python backend (`python -m jinn`, via `uv run` in local dev or bundled Python in M9+ packaged builds; `07-ui.md` §1) as a child process bound to `127.0.0.1`.

1. **Token generation:** Electron generates a cryptographically random per-session token in memory (minimum 32 random bytes, URL-safe string).
2. **Private token handoff (`stdin` kept open):** Electron writes a single JSON line (`{"token": "<session_token>"}` — plus optional `"dev_origin": "http://localhost:<vite_port>"` or `"http://127.0.0.1:<vite_port>"` only when loading from the Vite dev server) to the backend's `stdin`, flushes it, and **keeps `stdin` open** for the lifetime of the app. Tokens are never passed via CLI arguments or environment variables.
   - **Startup input & bind validation (backend):** If line 1 of `stdin` is missing (immediate EOF), malformed JSON, or lacks a valid non-empty `"token"` (or has an invalid `"dev_origin"` — when non-null, `"dev_origin"` must use `http`, host `localhost` or `127.0.0.1`, a numeric port `1..65535`, and no path, trailing slash, query, fragment, or embedded credentials), or if socket binding/startup fails, the backend writes a safe error message to `sys.stderr` (never logging token values) and exits immediately with a non-zero status code without emitting a readiness line.
3. **Parent-crash watcher (thread-safe on Windows):** After reading line 1 from `stdin`, the backend monitors `stdin` on a **dedicated daemon thread** using blocking reads (avoiding unreliable `asyncio` pipe reads on Windows) and notifies the event loop via `loop.call_soon_threadsafe(...)` on EOF. When Electron exits or crashes (`stdin` pipe closes), the backend initiates clean shutdown and terminates all spawned child processes (with Windows Job Object `KILL_ON_JOB_CLOSE` / POSIX cleanup in `13-os-adapter.md` §3 guarding against hard-kill orphans).
4. **Pre-bound listening ephemeral port:** The backend creates, binds, and calls `listen()` on a TCP socket on `127.0.0.1:0`, reads the OS-assigned port, and passes that listening socket to the Uvicorn server (so incoming connections queue cleanly as soon as readiness is announced).
5. **Readiness signal (`stdout` via saved original handle):** At process entrypoint startup (before importing or initializing libraries), the backend saves the original `sys.stdout` handle and immediately redirects `sys.stdout` to `sys.stderr` so stray `print()` calls or third-party library output can never corrupt the readiness stream. Only **after** FastAPI/Uvicorn startup has completed (either via a post-bind startup hook or during `lifespan` on the already-listening pre-bound socket), the backend writes the single JSON line (`{"port": <int>}\n`) exclusively to that saved original `stdout` handle and flushes it.
6. **Electron startup timeout, pipe draining & crash recovery:** Electron main continuously reads and drains **both `stdout` and `stderr`** for the **entire lifetime** of the backend child process (preventing OS pipe-buffer deadlocks when logs accumulate). Electron main waits for a valid `{"port": <int>}` line on `stdout` up to `BACKEND_STARTUP_TIMEOUT_SECONDS` (from UI `config`). If the timeout expires, `stdout` emits a non-JSON/invalid line, or the backend fails to spawn or exits before reporting readiness, Electron stops/cleans up the child process and notifies the renderer to show a friendly error with a **Restart backend** action (never an infinite spinner). Likewise, if the backend exits unexpectedly mid-session, the UI ends any active loading state (preserving any partial streamed text marked incomplete), displays a friendly error banner, and offers **Restart backend** — which spawns a fresh backend process with a **newly generated session token** and reconnects (`07-ui.md` §1 & §3).
7. **Strict `stdout` / `stderr` isolation:** The original `stdout` handle is reserved exclusively for that single readiness JSON line (`sys.stdout` itself is redirected to `sys.stderr`). Configure Uvicorn with `access_log=False` and an explicit `log_config` routing all output to `sys.stderr`. Spawned child processes (MCP servers, local speech workers) must never inherit the backend's original `stdout` handle.
8. **WebSocket endpoint:** The UI connects to `ws://127.0.0.1:<port>/ws` — never include the session token in the WebSocket URL query string.

---

## 2. Origin checks, authentication, and server hardening

Every WebSocket connection must pass strict Origin validation and first-frame authentication:

- **Origin check (before `accept()`):**
  - Refuse connections with a missing, `null`, or non-matching `Origin` header **before `accept()`** with **HTTP 403** (handshake refused — no WebSocket upgrade and no WebSocket close code).
  - Match `Origin` using **exact equality** against an allowed set (`origin in allowed_origins`) — never `startswith()` or prefix matching.
  - Built / `app://jinn` mode (default): allows **only** `"app://jinn"` (served via Electron's custom scheme; never `file://` or `localhost`).
  - Dev mode (only when Electron passes a validated `http://localhost:<port>` / `http://127.0.0.1:<port>` `dev_origin` in the `stdin` startup JSON): adds that single exact Vite origin for the session.
- **First-frame `auth` handshake (after `accept()`):**
  - Immediately after connecting, the client must send `{"type": "auth", "token": "<session_token>"}` as its very first frame within `AUTH_TIMEOUT_SECONDS`.
  - The backend compares tokens as UTF-8 `bytes` using `secrets.compare_digest(received.encode("utf-8"), expected.encode("utf-8"))` (constant-time, safe against `TypeError` on non-ASCII inputs).
  - If the first frame is not `type == "auth"`, contains malformed JSON, has a missing/invalid token, or times out, the backend immediately closes the connection with close code `1008` (Policy Violation) without sending any JSON `error` frame.
- **Server hardening:**
  - Disable FastAPI interactive docs endpoints (`docs_url=None`, `redoc_url=None`, `openapi_url=None`), set `access_log=False`, and route Uvicorn logs to `sys.stderr`.
  - Automated tests verify that neither API keys nor the WebSocket session token appear in logs.

---

## 3. Message envelope and typed constants

All WebSocket frames are UTF-8 JSON objects with a required `"type"` field:

```json
{
  "type": "<MESSAGE_TYPE>",
  "...": "payload fields"
}
```

- **Named constants only (`04-conventions.md` §7):** Every `"type"` string and `"code"` string is defined as a named constant once in `backend/` and once in `ui/`. Never scatter raw string literals in application code.
- **Independent protocol-parity tests (`03-testing.md` §7):** `ui/` and `backend/` remain completely independent projects (`01-repo-setup.md` §2) with no shared runtime or test-fixture folder. This document (`05-protocol.md`) is the single protocol specification: backend tests (`pytest`) verify Pydantic v2 wire models and constants against it, and UI tests (`Vitest`) independently verify TypeScript parsers, `RunOutcome` values, message constants, and error codes against it. Both sides' wire-constant and schema modules must carry a clear sync-warning comment noting that changing any wire string, field, or error code without updating the counterpart project and `05-protocol.md` will still pass isolated unit tests while breaking live UI ↔ backend communication.
- **Boundary validation:** Incoming JSON payloads on both sides are parsed and validated against typed schemas before handling. Unknown or malformed messages return a structured `error` frame without crashing the connection.

---

## 4. M1 message types

### UI → Backend

| Constant | Wire value | Payload fields | Purpose |
|---|---|---|---|
| `AUTH` | `"auth"` | `token: str` | Authenticate the newly opened WebSocket connection (must be first frame) |
| `CHAT_SEND` | `"chat.send"` | `request_id: str`, `content: str` | Send a user chat message for streaming response |
| `CHAT_CANCEL` | `"chat.cancel"` | `request_id: str` | Cancel an in-flight streaming response |
| `KEY_SAVE` | `"key.save"` | `request_id: str`, `provider: str`, `api_key: str` | Save provider API key to the OS keychain (replies with `key.status` or `error`) |
| `KEY_STATUS_GET` | `"key.status_get"` | `request_id: str`, `provider: str` | Ask whether a key is currently saved (never returns the key; replies with `key.status` or `error`) |

### Backend → UI

| Constant | Wire value | Payload fields | Purpose |
|---|---|---|---|
| `AUTH_OK` | `"auth.ok"` | — | Confirm WebSocket authentication succeeded |
| `CHAT_DELTA` | `"chat.delta"` | `request_id: str`, `delta: str` | Stream one incremental text chunk of the assistant answer |
| `CHAT_DONE` | `"chat.done"` | `request_id: str`, `outcome: str` | Signal run completion (`"completed"`, `"truncated"`, or `"cancelled"`) |
| `KEY_STATUS` | `"key.status"` | `request_id: str`, `provider: str`, `is_saved: bool` | Report whether a key is stored in the OS keychain (including confirmation of `key.save` with `is_saved: true`) |
| `ERROR` | `"error"` | `request_id: str \| None`, `code: str`, `message: str` | Report a friendly, actionable error |

- **Key & chat input validation:** `key.save` succeeds with `key.status` (`request_id`, same `provider`, `is_saved: true`); `key.status_get` succeeds with `key.status` (`request_id`, same `provider`, `is_saved: bool`). On failure, both return `error` carrying the matching `request_id` (`KEYCHAIN_ERROR` on keychain failure, or `INVALID_MESSAGE` if `request_id`, `api_key`, or `provider` is empty/whitespace). Likewise, `chat.send` with empty/whitespace `request_id` or `content` (and `chat.cancel` with empty/whitespace `request_id`) returns `error` (`INVALID_MESSAGE`).
- **M1 single-conversation & config scope:** In M1, `chat.send` omits `chat_id` and there is no chat-reset message — the backend routes all turns to a single implicit in-memory conversation keyed by `DEFAULT_CHAT_ID` (`"default"`). Provider/model selection is also omitted until M2 (§7), so M1 relies on `settings.json` (`12-storage.md` §2) for `active_provider`/`active_model` configuration during manual runs. In M3, `chat.send` adds `chat_id` alongside explicit "New chat", history list, load, and delete messages (§7).

---

## 5. Error payloads and codes

Every `error` message sent to the UI must explain **what happened** and **what to do next** (`04-conventions.md` §8) — never raw stack traces, exception names, local file paths, or API keys.

Initial M1 error codes (defined as constants on both sides; every user-facing message explains what happened and what to do next):

| Error code | When it happens | User-facing message |
|---|---|---|
| `INVALID_MESSAGE` | Malformed JSON, unknown WebSocket message type, or invalid/empty payload fields (such as empty/whitespace `request_id`, `content`, `api_key`, or `provider`) | `"Jinn received an invalid message from the interface. Try the action again or restart the app."` |
| `BUSY` | A chat run is already in progress on the session | `"A response is already in progress. Wait for it to finish or stop it before sending another message."` |
| `KEY_MISSING` | Selected provider requires an API key that is not stored | `"No API key is saved for this provider. Enter your API key in Settings to continue."` |
| `PROVIDER_AUTH_FAILED` | Provider rejected the API key (HTTP 401) | `"The API key was not accepted. Check your key in Settings and try again."` |
| `ACCESS_DENIED` | Key lacks access to the model or upstream proxy blocked it (HTTP 403) | `"Access to this model or endpoint was denied. Check your account permissions or provider settings."` |
| `MODEL_NOT_FOUND` | Requested model or endpoint was not found (HTTP 404) | `"The selected model was not found. Choose another model or verify it is installed on your provider."` |
| `CONTEXT_TOO_LONG` | Prompt/history exceeded context limit (HTTP 400 `context_length_exceeded`) | `"This message is too long for the model's context limit. Shorten your message and try again."` |
| `INVALID_REQUEST` | Provider rejected request parameters or tool schema (HTTP 400) | `"The provider could not process this request. Check your model configuration and try again."` |
| `QUOTA_EXCEEDED` | Provider billing/usage quota exhausted (HTTP 429 `insufficient_quota`) | `"Your API quota has been reached. Check your provider billing or switch to another provider."` |
| `RATE_LIMITED` | Temporary upstream rate limit (HTTP 429) | `"Too many requests were sent too quickly. Wait a moment and try again."` |
| `PROVIDER_UNREACHABLE` | Network/connection failure reaching provider (`APIConnectionError`) | `"Jinn could not reach the AI provider. Check your internet connection or local provider and try again."` |
| `PROVIDER_TIMEOUT` | Provider did not respond or stalled within `read` timeout (`APITimeoutError`) | `"The AI provider took too long to respond (a local model may still be loading). Wait a moment and try again."` |
| `PROVIDER_ERROR` | Upstream server error (5xx) or unexpected stream failure | `"The AI provider encountered an error. Wait a moment and try again."` |
| `MAX_ITERATIONS_REACHED` | Agent loop hit `MAX_AGENT_ITERATIONS` without a final response | `"Jinn stopped after reaching the maximum number of steps. Try breaking your request into smaller parts."` |
| `KEYCHAIN_ERROR` | OS keychain is locked or unavailable | `"Jinn could not access your OS keychain. Unlock your system keychain and try again."` |
| `STORAGE_ERROR` | Local settings or storage file could not be read, validated, or saved (`StorageError`) | `"Jinn could not read or save its local settings or data file. Check folder permissions or fix the damaged file and try again."` |

---

## 6. Concurrency, cancellation, and mid-stream failures

- **Single active WebSocket:** Jinn runs one desktop window, so only one authenticated WebSocket session is active at a time. If a new authenticated connection opens, any stale previous connection is closed cleanly (close code `1000`) and its active run is cancelled cleanly.
- **Single active chat run (`BUSY`):** Only one chat run executes at a time. If `chat.send` arrives while another run is active, the backend rejects the new request with an `error` frame (`code: "BUSY"`) rather than queuing or interleaving streams.
- **Cancellation:** Receiving `chat.cancel` for the active `request_id` or losing the WebSocket connection immediately cancels the running task, closes the upstream provider stream, and emits `chat.done` with `outcome: "cancelled"` (when the socket is still open). If `chat.cancel` arrives with a valid non-empty `request_id` that is no longer active (for example, right after `chat.done` finished), the backend ignores it as a harmless no-op rather than sending an error frame. Any partial text already streamed remains visible in the UI.
- **Mid-stream failure policy:** If an error occurs after one or more `chat.delta` chunks were sent, the backend emits `error` (carrying the same `request_id`) without emitting `chat.done`. The UI keeps already-received partial text visible marked as incomplete alongside the error banner, rather than erasing text mid-read.

---

## 7. Future protocol extensions

New message types are added here as later milestones arrive:
- **M2:** Catalog listing, provider/model selection, `base_url` override, and quick connectivity test.
- **M3:** Adds `chat_id` to `chat.send` plus "New chat", history list, load, and delete events.
- **M4:** Tool approval request and allow/refuse response events.
- **M7–M8:** Speech-to-text listening controls/transcripts and text-to-speech playback controls.
