# Backend and Agent Loop — Jinn

> This document defines the **backend architecture, provider-agnostic `LLMProvider` contract, `OpenAICompatProvider`, cancellable agent loop, conversation ownership, and concurrency rules**.
>
> - **Related:** `docs/architecture/00-master.md` §1 & §4, `docs/architecture/04-conventions.md`, `docs/architecture/05-protocol.md`, `docs/architecture/12-storage.md`, `docs/architecture/13-os-adapter.md`

---

## 1. Module responsibilities and type strategy

The backend lives as an installable Python package under `backend/` (e.g., `backend/jinn/`, launched via `python -m jinn`). Internal module names follow `04-conventions.md` (one job per file; no generic names like `utils`, `helpers`, `common`, `misc`, `manager`, or `data`).

### Dataclasses vs Pydantic

- **Internal domain types:** Use immutable `@dataclass(frozen=True, slots=True)` models (`Message`, `ToolSpec`, `ToolCall`, `StreamEvent`, `AgentEvent`, `ApprovalRequest`) for lightweight, zero-overhead streaming inside the agent loop and provider interface.
- **External boundary schemas:** Use **Pydantic `BaseModel`** only at trust boundaries (`05-protocol.md` WebSocket frames, `settings.json`, and M2 `catalog.json`) for strict input validation and protocol contract verification (`05-protocol.md`).

### Required shared modules (`04-conventions.md` §6–§8)

- **`backend/jinn/config.py` (`config`):** Developer-tuned constants only (`AUTH_TIMEOUT_SECONDS`, `MAX_AGENT_ITERATIONS`, context-trimming constants `FALLBACK_CONTEXT_WINDOW_TOKENS` / `CONTEXT_REPLY_MARGIN_TOKENS` / `MESSAGE_OVERHEAD_TOKENS` with numeric defaults maintained in `config.py`, granular `httpx.Timeout` values, `LLM_MAX_RETRIES = 0`, `DEFAULT_SYSTEM_PROMPT`, log rotation limits, allowed local origins, and initial default provider/base-URL constants with `DEFAULT_MODEL = None` until configured via `settings.json` or M2). Pass values in rather than reading globals deep inside functions.
- **`backend/jinn/constants.py` (`constants`):** Named constants for WebSocket message types (`05-protocol.md` §4), error codes (`05-protocol.md` §5), provider turn finish reasons (`stop`, `tool_calls`, `length`), agent run outcomes (`completed`, `truncated`, `cancelled`), stored turn statuses (`completed`, `truncated`, `cancelled`, `failed`), and shared setting/keychain identifiers.
- **`backend/jinn/errors.py` (`errors`):** Specific domain exception classes (`KeychainError`, `StorageError`, `ProviderError`, `ProtocolError`) and mapping from each error code to the canonical friendly user message (`05-protocol.md` §5).

Core domain boundaries:
- Thin FastAPI & WebSocket transport layer (`05-protocol.md`): disables `/docs`, `/redoc`, `/openapi.json`, and `access_log` with Uvicorn `log_config` on `sys.stderr`; redirects `sys.stdout` to `sys.stderr` at startup, validates `stdin` line 1 (exiting non-zero with a `stderr` message and empty `stdout` on EOF/invalid input), pre-binds `127.0.0.1:0`, and writes the readiness JSON solely to the saved original `stdout` handle after startup completes; refuses invalid `Origin` before `accept()` with HTTP 403 and closes failed/timed-out first-frame `auth` (`secrets.compare_digest` on UTF-8 bytes) with `1008` and no JSON `error` frame; watches `stdin` on a dedicated daemon thread (`call_soon_threadsafe` on EOF) to shut down cleanly and terminate all spawned child processes (backed by `13-os-adapter.md` §3 Windows Job Object `KILL_ON_JOB_CLOSE` / POSIX cleanup against hard kills); translates `AgentEvent`s ↔ WebSocket JSON frames.
- `LLMProvider` interface + `OpenAICompatProvider`
- Thin, cancellable `AgentLoop` (protocol-agnostic — emits domain events to `AgentEventSink` and delegates any tool calls solely through `ToolExecutor`, with zero direct access to MCP or approval logic)
- `ToolExecutor` interface (`execute(call: ToolCall) -> Awaitable[str]`, implemented in M4+ by the safety layer wrapping the allow-list, `ApprovalChannel`, action log, and MCP client)
- `ChatStore` (`InMemoryChatStore` in M1; `SqliteChatStore` in M3 per `12-storage.md`), `SettingsStore` (`12-storage.md`), and `OSAdapter` (`13-os-adapter.md`)

---

## 2. `LLMProvider` interface and normalized types

The agent loop depends solely on `LLMProvider` and domain dataclasses — it never imports provider SDKs or constructs OpenAI-shaped dicts (`00-master.md` §1 & §4 Rule 3):

### Input dataclasses

- **`Message`:** `role` (`"system" | "user" | "assistant" | "tool"`), `content: str`, optional `tool_calls: tuple[ToolCall, ...]`, and optional `tool_call_id: str`.
- **`ToolSpec`:** `name: str`, `description: str`, and `parameters_schema: dict[str, Any]` (JSON Schema).
- **`ToolCall`:** `id: str`, `name: str`, and `arguments: dict[str, Any]` (plus optional `raw_arguments_error: str | None = None` when upstream tool JSON fails parsing so the loop can feed a tool error result back to the model instead of killing the run).

### Streaming method and events

- **Method:** `stream(messages: Sequence[Message], tools: Sequence[ToolSpec] | None = None) -> AsyncIterator[StreamEvent]`
- **`StreamEvent` union (normalized dataclasses):**
  1. **`TextDeltaEvent(text: str)`** — Incremental text chunk of the assistant response.
  2. **`ToolCallEvent(tool_call: ToolCall)`** — One **complete, assembled** tool call (`id`, `name`, parsed `arguments` or `raw_arguments_error`). Providers must never leak partial tool-call streaming fragments to the loop.
  3. **`DoneEvent(finish_reason: ProviderFinishReason)`** where `ProviderFinishReason = Literal["stop", "tool_calls", "length"]` — Signals the end of a single provider response turn (`"length"` indicates model output hit the token cap). Provider finish reasons are strictly distinct from agent run outcomes (§4).
- **Cancellation & client cleanup contract:** Cancelling the consuming `asyncio.Task` or closing the async iterator (`aclose()`) must immediately close the underlying HTTP stream (`httpx` / SDK stream context) so no upstream tokens or sockets linger. Providers also expose `aclose() -> Awaitable[None]` so replaced or finished client instances (e.g. `AsyncOpenAI`) close cleanly without leaking HTTP connection pools.
- **Extensibility:** Any future non-OpenAI-compatible provider implements this same interface and plugs in without modifying the agent loop or UI.

---

## 3. `OpenAICompatProvider`

- Uses the official `openai` Python SDK (`AsyncOpenAI`) configured with `base_url`, `api_key`, `model`, `max_retries=LLM_MAX_RETRIES` (`0` — disabling silent SDK retries so `RATE_LIMITED` and latency remain explicit), and `httpx.Timeout(None, connect=..., read=..., write=..., pool=...)`.
  - **Why granular `httpx.Timeout` with no total timeout:** `read` timeout covers waiting for the first byte after sending a prompt as well as idle gaps between streamed chunks. Cold-starting a local Ollama model on an 8 GB CPU-only laptop can take tens of seconds before the first token arrives, and long streaming responses must not be killed mid-stream while tokens continue arriving. Setting `read` longer than cold-start load time, keeping `connect` short, and leaving total timeout unset (`None`) prevents premature cutoffs.
- **Provider lifecycle (no stale startup singleton):** Never instantiate a permanent `OpenAICompatProvider` once at process startup (otherwise saving a key via `key.save` or changing settings would keep failing until app restart). At the start of each `chat.send` run, read current `Settings` (`SettingsStore`) and the API key (`OSAdapter`) to build the active provider (or rebuild whenever settings or keys change), and call `await provider.aclose()` on the finished or replaced `AsyncOpenAI` client (and on shutdown) so `key.save` and settings updates work immediately on the next chat without restart and leak no HTTP pools.
- **Settings-driven `base_url`, model guard, and optional key:** `base_url` and optional `api_key` always come from configuration/settings and `OSAdapter` (never hardcoded to `localhost` inside the adapter — `http://localhost:11434/v1` is only the catalog/config default for local Ollama, and a dummy key is used only when the active provider requires no key and none is stored). Before the M2 catalog exists, M1 resolves built-in defaults by provider ID (`"openai"` defaults to OpenAI's API base URL and requires a stored key; `"ollama"` defaults to `http://localhost:11434/v1` and requires no key, allowing local Ollama testing via `settings.json` without an OpenAI key). If a required provider API key is missing, fail cleanly with `KEY_MISSING`; if `active_model` is unset (`None`/blank — the default before a model is configured in `settings.json` or via M2 Settings/catalog), fail cleanly with `MODEL_NOT_FOUND` before issuing an upstream request.
- **Ollama `/v1` context-window note:** Ollama's OpenAI-compatible `/v1/chat/completions` endpoint relies on Ollama's server/model context default (typically `4096` tokens unless configured via `OLLAMA_CONTEXT_LENGTH` or a `Modelfile`), and standard OpenAI payloads do not guarantee per-request `num_ctx`. Long chats or large tool outputs can silently truncate from the front upstream (evicting the system prompt first). Match Ollama's default trimmer budget to Ollama's server default (`4096` tokens in catalog/config) so local runs do not overflow upstream, and show a friendly hint (pointing to `OLLAMA_CONTEXT_LENGTH` or `Modelfile`) whenever a catalog model needs or supports a larger context than the server default (`08-ai-sources-catalog.md`).
- **Tool-call normalization (fragment assembly and local-model quirks):**
  - OpenAI streams tool calls as indexed fragments (`index`, `id`, `function.name`, partial JSON `function.arguments`). `OpenAICompatProvider` buffers fragments by index and emits a single complete `ToolCallEvent` per call once the turn finishes.
  - **Empty arguments (`""`):** Treat empty or whitespace-only arguments (common on no-arg tools) as `{}`.
  - **Missing or duplicate `id`s:** Generate unique fallback `id`s whenever an endpoint omits or duplicates tool call IDs within a turn.
  - **Malformed tool JSON:** Do **not** abort the run with `ProviderError`; set `arguments={}` and record `raw_arguments_error` on `ToolCall` so the agent loop returns a tool error `Message` allowing the model to self-correct while keeping next-turn serialization valid JSON.
  - **Finish reason normalization & edge cases:** Map legacy `"function_call"` → `DoneEvent("tool_calls")`, and when an endpoint emits `"stop"` alongside assembled tool calls, normalize to `DoneEvent("tool_calls")` (never overwrite `"length"` to `"tool_calls"`). If the stream ends with `"content_filter"`, an unknown finish reason, or a missing `finish_reason`, raise `ProviderError(PROVIDER_ERROR)`.
- **Exception/code-based error mapping (never substring-matching error messages):**

| SDK exception / condition | Mapped `ErrorCode` (`05-protocol.md` §5) |
|---|---|
| `AuthenticationError` (401) | `PROVIDER_AUTH_FAILED` |
| `PermissionDeniedError` (403) | `ACCESS_DENIED` |
| `NotFoundError` (404) | `MODEL_NOT_FOUND` |
| `BadRequestError` (400) with `error.code == "context_length_exceeded"` | `CONTEXT_TOO_LONG` |
| Other `BadRequestError` (400) | `INVALID_REQUEST` |
| `RateLimitError` (429) with `error.code == "insufficient_quota"` | `QUOTA_EXCEEDED` |
| Other `RateLimitError` (429) | `RATE_LIMITED` |
| `APITimeoutError` | `PROVIDER_TIMEOUT` |
| `APIConnectionError` | `PROVIDER_UNREACHABLE` |
| `InternalServerError` (5xx) / other `APIStatusError` / broken stream | `PROVIDER_ERROR` |

- **Exception-order requirement:** Catch `APITimeoutError` **before** `APIConnectionError` because `APITimeoutError` inherits from `APIConnectionError` in the `openai` SDK — catching `APIConnectionError` first would misclassify timeouts as `PROVIDER_UNREACHABLE`.
- **Safe logging:** Log only structured metadata (`error_code`, `status_code`, `request_id`, exception class) — **never** log `str(exc)`, API keys, authorization headers, or raw request/response payloads (OpenAI 401 exception messages contain masked key prefixes/suffixes).

---

## 4. Cancellable agent loop, conversation ownership, and concurrency

The agent loop is protocol-agnostic, bounded, and structured from M1 for M3/M4 growth without interface rewrites:

### Conversation state and system prompt

- **`ChatStore` seam (M1 single conversation → M3 multi-chat):** In M1, `chat.send` omits `chat_id` and there is no chat-reset message — the backend routes all turns to a single implicit in-memory conversation keyed by `DEFAULT_CHAT_ID` (`"default"`) inside `InMemoryChatStore` (bounded in LLM prompts by the context trimmer below). In M3, `chat.send` adds `chat_id` alongside explicit "New chat", history list, load, and delete messages backed by `SqliteChatStore` (`05-protocol.md` §4 & §7, `12-storage.md`).
- **System prompt:** Built from `DEFAULT_SYSTEM_PROMPT` in `config` (extended in M4 with tool-use and untrusted-data boundaries) and placed as the leading `system` `Message` when assembling LLM context.
- **History-trimming invariants & token budget:** Before calling `LLMProvider.stream(...)`, the context trimmer enforces the active model's `context_window` from the catalog (falling back to `FALLBACK_CONTEXT_WINDOW_TOKENS` in `config.py` during M1 or when unset). Tokens are estimated using a zero-dependency heuristic (`characters / 4` plus `MESSAGE_OVERHEAD_TOKENS` and `CONTEXT_REPLY_MARGIN_TOKENS` reserved for the reply, using `max(0, window - margin)` as the input budget, with exact numeric defaults defined solely in `config.py`) — **never** add `tiktoken` or another tokenizer library without an approved ADR. The trimmer drops oldest middle turns to stay within budget and **must never drop** the `system` message or the latest `user` message (nor split an assistant `tool_calls` message from its matching `tool` responses).

### Loop lifecycle and tool/approval invariants

1. Each run executes inside a dedicated, cancellable `asyncio.Task` tracked by `request_id`.
2. Loads prior non-failed turns (`"completed"`, `"truncated"`, and `"cancelled"`) for `chat_id` from `ChatStore`, prepends the system prompt, appends the new `user` message, and trims context.
3. Loops up to `MAX_AGENT_ITERATIONS` (from `config`):
   - Calls `LLMProvider.stream(trimmed_messages, tools)`, emitting domain event `AgentTextDelta(request_id, text)` for each `TextDeltaEvent` and collecting `ToolCallEvent`s and assistant text.
   - Reads `DoneEvent.finish_reason` (`ProviderFinishReason`):
     - If `"tool_calls"` and a `ToolExecutor` is attached (M4+): appends the assistant `Message`, then **for every `ToolCall` in `assistant.tool_calls`**, either feeds `raw_arguments_error` back as a tool error result or calls `await tool_executor.execute(call)` and always appends a matching `Message(role="tool", tool_call_id=call.id, content=...)` — whether executed, failed, timed out, or denied (`"Tool call denied by user."` / `"Approval timed out."`). Never leave an unmatched `tool_call_id` in conversation history. `AgentLoop` never sees an MCP client, allow-list, or `request_approval`.
     - If `"stop"`, appends the completed assistant `Message` (`"completed"`) to `ChatStore` and finishes with `AgentCompleted(request_id, outcome="completed")`.
     - If `"length"`, discards any assembled/partial tool calls (storing **only** the assistant text with `tool_calls=()` so the 1:1 `tool` `Message` invariant is never broken), appends the truncated text-only assistant `Message` (`"truncated"`), and finishes with `AgentCompleted(request_id, outcome="truncated")`.
4. **Safety layer implements `ToolExecutor` (M4+):**
   - The safety layer implements `ToolExecutor` (`execute(call: ToolCall) -> Awaitable[str]`) and is the **only** component holding the MCP client (`00-master.md` §4 Rule 5).
   - Inside `execute(call)`, the safety layer checks the pinned built-in local read-only allow-list (excluding `web_fetch`, `web_search`, writes/exec, and **all** third-party MCP tools), calls `ApprovalChannel.request_approval(request)` when approval is required, records a readable action log entry (allowed or refused), and invokes the MCP client only if allow-listed or approved.
   - `ApprovalRequest` carries `approval_id: str`, `tool_name: str`, and the **exact parsed `ToolCall.arguments`** (never a model-authored summary or description).
   - **Explicit approve only:** Only an explicit user approval resolves `request_approval(...)` as `True`. Timeout, cancellation, or WebSocket disconnect all resolve as deny (`False`).
5. **Iteration cap reached:** If the loop exhausts `MAX_AGENT_ITERATIONS` without a final `"stop"` or `"length"` completion, it emits `AgentFailed(request_id, error_code=MAX_ITERATIONS_REACHED)` (never `AgentCompleted`).
6. **Cancellation & mid-stream failure partial-text policy:**
   - **On cancellation (`chat.cancel` / disconnect):** Closes the provider stream, emits `AgentCompleted(request_id, outcome="cancelled")` (when the socket is still open), and saves the exchange in `ChatStore` with `"cancelled"` status so both the UI and subsequent LLM history retain the work performed: keep the triggering `user` prompt, any completed 1:1 `assistant(tool_calls)` + `tool` pairs from earlier iterations, and any partial assistant text (or a minimal `"[Cancelled by user]"` marker if cancelled before any text arrived). Any tool call interrupted mid-execution or while waiting for approval receives `"Tool call cancelled by user."` as its `tool` result (or unfinished partial tool fragments from the interrupted final stream turn are discarded) so the 1:1 `tool_call_id` invariant stays intact.
   - **On mid-stream error:** Emits `AgentFailed(request_id, error_code)` (never `AgentCompleted`) and records the triggering `user` message plus any partial assistant text in `ChatStore` with `"failed"` display status — excluding the entire `"failed"` turn (triggering `user` prompt, partial text, and any uncommitted in-run tool steps) from subsequent LLM history so retries stay clean.

### Thin transport mapping, `AgentEventSink`, and `ToolExecutor`

- `AgentLoop` accepts a typed `AgentEventSink` (`emit(event: AgentEvent) -> Awaitable[None]`) and an optional `ToolExecutor` (`execute(call: ToolCall) -> Awaitable[str]`). It emits **domain events** (`AgentTextDelta`, `AgentCompleted(request_id, outcome: RunOutcome)` where `RunOutcome = Literal["completed", "truncated", "cancelled"]`, and `AgentFailed`) only — never WebSocket frame strings.
- `ApprovalChannel` (`request_approval(request: ApprovalRequest) -> Awaitable[bool]`, M4+) is passed exclusively to the safety layer's `ToolExecutor` implementation, never to `AgentLoop`.
- The WebSocket transport layer maps `AgentEvent`s to `05-protocol.md` wire messages (`chat.delta`, `chat.done`, `error`).

### Concurrency rules

- **One active run at a time:** Reject concurrent `chat.send` requests while a run is active with `error` (`code: "BUSY"`).
- **One active UI WebSocket:** A newly authenticated connection supersedes and closes any stale previous WebSocket, cancelling any leftover active run cleanly (`05-protocol.md` §6).
- **Clean cancellation:** `chat.cancel` or WebSocket disconnect cancels the active run task, closing the `OpenAICompatProvider` stream immediately.

### Must-not rules

- **Must not** import `openai` or any provider SDK inside `AgentLoop` or the WebSocket transport layer.
- **Must not** pass an MCP client or `ApprovalChannel` (`request_approval`) into `AgentLoop`, or let `AgentLoop` inspect allow-lists (`AgentLoop` may call tools only via `ToolExecutor.execute(call)`).
- **Must not** cache a startup `LLMProvider` (or missing-key failure) across `key.save` or settings changes without rebuilding and closing the old client via `aclose()`.
- **Must not** store mutable session/provider state in module-level globals (pass `LLMProvider` / provider resolver, `ChatStore`, `OSAdapter`, `SettingsStore`, `AgentEventSink`, and optional `ToolExecutor` explicitly).
- **Must not** expose raw protocol strings inside `AgentLoop` (domain events map in the transport layer).
- **Must not** log `str(exc)`, API keys, or WebSocket session tokens, or match upstream error strings by substring.
- **Must not** leave an assistant `tool_calls` message without 1:1 matching `tool` `Message`s, treat timeout/disconnect as approval, or include `"failed"` turns (or dangling tool calls) in subsequent LLM context.

---

## 5. Testing (`03-testing.md`)

- Tests inject `FakeOSAdapter`, `tmp_path`, `InMemoryChatStore`, `FakeProvider` / `FakeEventSink` / `FakeToolExecutor`, and a FastAPI fake LLM server bound to `127.0.0.1` on an ephemeral port.
- Async tests use `pytest-asyncio`.
- Required M1 test scenarios:
  - **Shared `LLMProvider` contract suite:** Parameterized contract tests running identically against both `FakeProvider` and `OpenAICompatProvider` (via fake LLM server) verifying text streaming, tool-call fragment assembly, empty `""` arguments → `{}`, missing/duplicate ID normalization, `"stop"` with tool calls and legacy `"function_call"` → `DoneEvent("tool_calls")`, malformed tool JSON → `raw_arguments_error` (not run crash), `"content_filter"` / unknown / missing `finish_reason` → `PROVIDER_ERROR`, `"length"` preserving `DoneEvent("length")` (with `AgentLoop` discarding partial tool calls and storing text-only `"truncated"` without breaking the 1:1 `tool` `Message` invariant), and stream cancellation.
  - **Granular timeouts (`httpx.Timeout`):** Fake server delays first byte longer than a short overall/read fixture threshold while within `LLM_READ_TIMEOUT_SECONDS` (plus multi-chunk stream whose total runtime exceeds `LLM_READ_TIMEOUT_SECONDS` with short inter-chunk gaps), proving no total timeout cuts off slow cold starts or active streams, while exceeding `read` timeout maps `APITimeoutError` → `PROVIDER_TIMEOUT`.
  - **Cancellation & iteration cap:** `chat.cancel` and WebSocket disconnect cancel the active run task, verify the fake server observes closed upstream connection, and emit `outcome="cancelled"`; exhausting `MAX_AGENT_ITERATIONS` emits `AgentFailed(MAX_ITERATIONS_REACHED)`.
  - **Trimmer & partial-turn invariants:** Trimmer enforces the `context_window` budget using the `characters / 4` (+ safety margin) estimate, dropping oldest middle turns without ever dropping `system` or latest `user` message (or splitting `tool_calls` from `tool` responses); `"completed"`, `"truncated"`, and `"cancelled"` turns (preserving completed 1:1 tool pairs, partial text, or a cancelled marker) stay included in subsequent LLM history with valid 1:1 tool integrity, whereas `"failed"` turns (triggering `user` prompt, partial assistant text, and uncommitted tool steps) are retained for display only and excluded from subsequent LLM history.
  - **Mid-stream disconnect / broken stream:** Partial deltas followed by disconnect/error emit `AgentFailed` / `error` (never `chat.done`).
  - **Key-save without restart:** Starting a WebSocket session with no saved key rejects `chat.send` with `KEY_MISSING`; saving a key via `key.save` (receiving `key.status` with `is_saved: true`) immediately enables the next `chat.send` against the fake LLM server in the same session without restarting the backend, and closes any replaced/finished provider client cleanly via `aclose()`.
  - **Complete error-code coverage:** Scripted fake server + `FakeOSAdapter` tests covering every error code (`INVALID_MESSAGE`, `BUSY`, `KEY_MISSING`, `PROVIDER_AUTH_FAILED`, `ACCESS_DENIED`, `MODEL_NOT_FOUND`, `CONTEXT_TOO_LONG`, `INVALID_REQUEST`, `QUOTA_EXCEEDED`, `RATE_LIMITED`, `PROVIDER_UNREACHABLE`, `PROVIDER_TIMEOUT`, `PROVIDER_ERROR`, `MAX_ITERATIONS_REACHED`, `KEYCHAIN_ERROR`, `STORAGE_ERROR`) and asserting zero key/token/`str(exc)` leaks in logs.
