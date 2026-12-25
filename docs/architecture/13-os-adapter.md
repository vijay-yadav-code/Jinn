# OS Adapter — Jinn

> This document defines the **single isolation boundary for all OS-specific behavior** across Windows, macOS, and Linux.
>
> - **Related:** `docs/architecture/00-master.md` §4 Rule 4, `docs/architecture/03-testing.md` §4.2

---

## 1. Rule and two isolated boundaries

All OS-dependent behavior in `backend/` goes through two physically separate OS adapter boundaries (with zero shared imports between `jinn` and `mcp_tools`):

- **Backend-only `OSAdapter` (inside `jinn`):** Handles OS keychain access (`save_api_key`, `get_api_key`, `delete_api_key`), platform app-data directory resolution (`get_app_data_path`), private file hardening, and child-process lifecycle/orphan prevention.
- **Tool-server `ToolOSAdapter` (inside `mcp_tools`, M4+):** Handles non-keychain OS capabilities needed by built-in MCP tool servers (shell selection, opening apps/files, system info, clipboard). `mcp_tools` is a separate package from `jinn` and never imports `jinn` modules or `keyring`/keychain APIs (receiving any required key only via spawn env vars per `00-master.md` §4 Rule 9).
- No other production module in `jinn` or `mcp_tools` may branch on `sys.platform` / `os.name` or call `keyring`, platform app-data conventions, OS shells, clipboard APIs, system-info APIs, or OS launch commands directly.

---

## 2. Backend `OSAdapter` interface (M1)

M1 requires two capabilities from `OSAdapter`:

### 2.1 Keychain secret storage (backend-only)

- Backed in production by **`keyring`** using a fixed service name constant (e.g., `"jinn"`).
- Operations:
  - `save_api_key(provider_id: str, api_key: str) -> None`
  - `get_api_key(provider_id: str) -> str | None`
  - `delete_api_key(provider_id: str) -> None`
- Raise a specific named `KeychainError` when the OS keychain is locked or unavailable. Never include secret values in error messages or logs.

### 2.2 App-data directory resolution

- Operation:
  - `get_app_data_path() -> Path`
- Resolves a platform-standard directory using `pathlib.Path` (and ensures the directory exists):
  - **Windows:** `%APPDATA%\Jinn` (fallback `Path.home() / "AppData" / "Roaming" / "Jinn"`)
  - **macOS:** `~/Library/Application Support/Jinn`
  - **Linux:** `$XDG_DATA_HOME/jinn` (fallback `~/.local/share/jinn`)

---

## 3. Child process lifecycle & orphan prevention

When the backend spawns child processes (MCP servers in M4+, local speech workers in M7–M8):

- Child processes must never inherit the backend's `stdout` pipe (`05-protocol.md` §1).
- `OSAdapter` provides cross-platform child process tracking/termination so a hard-kill of the backend does not leave orphaned children consuming RAM:
  - **Windows:** Assign spawned child processes to a **Windows Job Object** configured with `JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE` so closing/killing the backend automatically terminates all descendants.
  - **macOS / Linux:** Track spawned child process groups and terminate them cleanly on shutdown.

---

## 4. Tool-server `ToolOSAdapter` (M4–M5)

When M4 and M5 introduce built-in local tool servers under `mcp_tools/`, their non-keychain OS adapter (`ToolOSAdapter`) provides:
- **Shell selection (M4):** Resolving the platform shell (`cmd`/PowerShell on Windows vs `sh` on macOS/Linux) for the built-in shell tool server.
- **Opening files or applications safely (M5):** Launching targets (`open_target`) using argument-list process launches (`04-conventions.md` §3).
- **System info (M5):** Cross-platform OS, hardware, and runtime metadata queries.
- **Clipboard read/write (M5):** Behind explicit interface methods so tests can inject fakes (`03-testing.md` §4).

---

## 5. Test doubles

Automated tests **never** touch the real OS keychain, real app-data folder, real clipboard, or real external apps (`03-testing.md` §1). Tests inject fakes:
- **`FakeOSAdapter` (M1+):** An in-memory dictionary for secrets (with scripted failure support and call recording) plus pytest's `tmp_path` for `get_app_data_path()`.
- **`FakeToolOSAdapter` (M4–M5+):** Scripted shell responses, fake clipboard state, fake system info, and call recording for `open_target`.
