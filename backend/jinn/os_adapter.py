"""OS isolation adapter for keychain access, app-data paths, and child cleanup."""

from __future__ import annotations

import ctypes
import logging
import os
import signal
import stat
import subprocess
import sys
import threading
import time
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import IO, Protocol

import keyring
import keyring.backend
import keyring.backends.fail
import keyring.backends.null
import keyring.errors

from jinn.config import DEFAULT_CONFIG, BackendConfig
from jinn.constants import (
    APP_DATA_DIR_NAME_LINUX,
    APP_DATA_DIR_NAME_MACOS,
    APP_DATA_DIR_NAME_WINDOWS,
    KEYCHAIN_SERVICE_NAME,
    LOGGER_NAME,
)
from jinn.errors import KeychainError
from jinn.logging_setup import SecretRegistry

logger = logging.getLogger(f"{LOGGER_NAME}.os_adapter")

_POSIX_PRIVATE_FILE_MODE = stat.S_IRUSR | stat.S_IWUSR
_WIN_JOB_OBJECT_EXTENDED_LIMIT_INFO_CLASS = 9
_WIN_JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE = 0x2000
_WIN_PROCESS_TERMINATE = 0x0001
_WIN_PROCESS_SET_QUOTA = 0x0100


class KeyringClientProtocol(Protocol):
    """Minimal protocol matching the keyring module functions used by Jinn."""

    def get_keyring(self) -> object:
        """Return the currently active keyring backend."""
        ...

    def set_password(self, service_name: str, username: str, password: str) -> None:
        """Store a password in the keyring."""
        ...

    def get_password(self, service_name: str, username: str) -> str | None:
        """Retrieve a password from the keyring."""
        ...

    def delete_password(self, service_name: str, username: str) -> None:
        """Delete a password from the keyring."""
        ...


class ManagedChildProcess:
    """Wrapper around a tracked child process spawned via OSAdapter."""

    def __init__(self, process: subprocess.Popen[bytes]) -> None:
        self._process = process

    @property
    def pid(self) -> int:
        """Return the operating system process identifier."""
        return self._process.pid

    @property
    def returncode(self) -> int | None:
        """Return the child exit code if it has terminated."""
        return self._process.returncode

    @property
    def stdin(self) -> IO[bytes] | None:
        """Return the child's stdin pipe if configured."""
        return self._process.stdin

    @property
    def stdout(self) -> IO[bytes] | None:
        """Return the child's stdout pipe if configured."""
        return self._process.stdout

    @property
    def stderr(self) -> IO[bytes] | None:
        """Return the child's stderr pipe if configured."""
        return self._process.stderr

    def poll(self) -> int | None:
        """Check whether the child process has terminated."""
        return self._process.poll()

    def wait(self, timeout: float | None = None) -> int:
        """Wait for the child process to exit and return its exit code."""
        return self._process.wait(timeout=timeout)

    def terminate(self) -> None:
        """Request graceful termination of the child process."""
        self._process.terminate()

    def kill(self) -> None:
        """Forcefully kill the child process."""
        self._process.kill()


class OSAdapter(Protocol):
    """Interface isolating all OS-specific capabilities behind one boundary."""

    def save_api_key(self, provider_id: str, api_key: str) -> None:
        """Save an API key for the given provider in secure storage."""
        ...

    def get_api_key(self, provider_id: str) -> str | None:
        """Read the saved API key for the given provider, or None if missing."""
        ...

    def delete_api_key(self, provider_id: str) -> None:
        """Delete the saved API key for the given provider if present."""
        ...

    def get_app_data_path(self) -> Path:
        """Resolve and create the platform-standard Jinn app-data directory."""
        ...

    def harden_private_file(self, path: Path) -> None:
        """Apply restrictive user-only permissions to a local file where supported."""
        ...

    def spawn_child_process(
        self,
        args: Sequence[str],
        *,
        cwd: Path | None = None,
        env: Mapping[str, str] | None = None,
        stdin_pipe: bool = False,
        stdout_pipe: bool = False,
        stderr_pipe: bool = False,
    ) -> ManagedChildProcess:
        """Spawn a tracked child process with orphan prevention and stdout isolation."""
        ...

    def terminate_child_processes(
        self, *, timeout_seconds: float | None = None
    ) -> None:
        """Terminate all still-running tracked child processes."""
        ...

    def close(self) -> None:
        """Release OS resources and terminate any active child processes."""
        ...


if sys.platform == "win32":
    from ctypes import wintypes

    class _JobObjectBasicLimitInformation(ctypes.Structure):
        _fields_ = [
            ("PerProcessUserTimeLimit", wintypes.LARGE_INTEGER),
            ("PerJobUserTimeLimit", wintypes.LARGE_INTEGER),
            ("LimitFlags", wintypes.DWORD),
            ("MinimumWorkingSetSize", ctypes.c_size_t),
            ("MaximumWorkingSetSize", ctypes.c_size_t),
            ("ActiveProcessLimit", wintypes.DWORD),
            ("Affinity", ctypes.c_size_t),
            ("PriorityClass", wintypes.DWORD),
            ("SchedulingClass", wintypes.DWORD),
        ]

    class _IoCounters(ctypes.Structure):
        _fields_ = [
            ("ReadOperationCount", ctypes.c_uint64),
            ("WriteOperationCount", ctypes.c_uint64),
            ("OtherOperationCount", ctypes.c_uint64),
            ("ReadTransferCount", ctypes.c_uint64),
            ("WriteTransferCount", ctypes.c_uint64),
            ("OtherTransferCount", ctypes.c_uint64),
        ]

    class _JobObjectExtendedLimitInformation(ctypes.Structure):
        _fields_ = [
            ("BasicLimitInformation", _JobObjectBasicLimitInformation),
            ("IoInfo", _IoCounters),
            ("ProcessMemoryLimit", ctypes.c_size_t),
            ("JobMemoryLimit", ctypes.c_size_t),
            ("PeakProcessMemoryUsed", ctypes.c_size_t),
            ("PeakJobMemoryUsed", ctypes.c_size_t),
        ]

    class _WindowsJobController:
        """Owns a Windows Job Object with KILL_ON_JOB_CLOSE for child cleanup."""

        def __init__(self) -> None:
            kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
            kernel32.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
            kernel32.CreateJobObjectW.restype = wintypes.HANDLE
            kernel32.SetInformationJobObject.argtypes = [
                wintypes.HANDLE,
                ctypes.c_int,
                ctypes.c_void_p,
                wintypes.DWORD,
            ]
            kernel32.SetInformationJobObject.restype = wintypes.BOOL
            kernel32.OpenProcess.argtypes = [
                wintypes.DWORD,
                wintypes.BOOL,
                wintypes.DWORD,
            ]
            kernel32.OpenProcess.restype = wintypes.HANDLE
            kernel32.AssignProcessToJobObject.argtypes = [
                wintypes.HANDLE,
                wintypes.HANDLE,
            ]
            kernel32.AssignProcessToJobObject.restype = wintypes.BOOL
            kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
            kernel32.CloseHandle.restype = wintypes.BOOL

            self._kernel32 = kernel32
            self._job_handle: int | None = None

        def ensure_job(self) -> int:
            """Create and configure the Job Object once on demand."""
            if self._job_handle is not None:
                return self._job_handle

            job_handle = self._kernel32.CreateJobObjectW(None, None)
            if not job_handle:
                err = ctypes.get_last_error()
                raise OSError(err, "Failed to create Windows Job Object")

            info = _JobObjectExtendedLimitInformation()
            info.BasicLimitInformation.LimitFlags = (
                _WIN_JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
            )
            ok = self._kernel32.SetInformationJobObject(
                job_handle,
                _WIN_JOB_OBJECT_EXTENDED_LIMIT_INFO_CLASS,
                ctypes.byref(info),
                ctypes.sizeof(info),
            )
            if not ok:
                err = ctypes.get_last_error()
                self._kernel32.CloseHandle(job_handle)
                raise OSError(err, "Failed to configure Windows Job Object limits")

            self._job_handle = int(job_handle)
            return self._job_handle

        def assign_pid(self, pid: int) -> bool:
            """Attach a running child process to the Job Object."""
            job_handle = self.ensure_job()
            proc_handle = self._kernel32.OpenProcess(
                _WIN_PROCESS_SET_QUOTA | _WIN_PROCESS_TERMINATE,
                False,
                pid,
            )
            if not proc_handle:
                return False
            try:
                ok = self._kernel32.AssignProcessToJobObject(job_handle, proc_handle)
                return bool(ok)
            finally:
                self._kernel32.CloseHandle(proc_handle)

        def close(self) -> None:
            """Close the Job Object handle, terminating any remaining members."""
            if self._job_handle is not None:
                self._kernel32.CloseHandle(self._job_handle)
                self._job_handle = None


class _JobControllerProtocol(Protocol):
    """Internal protocol for platform-specific job cleanup controllers."""

    def ensure_job(self) -> int:
        """Create and configure the job controller if needed."""
        ...

    def assign_pid(self, pid: int) -> bool:
        """Assign a running process ID to the job controller."""
        ...

    def close(self) -> None:
        """Release the job controller handle."""
        ...


def _normalize_provider_id(provider_id: str) -> str:
    normalized = provider_id.strip()
    if not normalized:
        raise ValueError("provider_id must not be empty.")
    return normalized


def _is_insecure_keyring_backend(backend: object) -> bool:
    if isinstance(
        backend,
        (keyring.backends.fail.Keyring, keyring.backends.null.Keyring),
    ):
        return True

    backend_id = f"{type(backend).__module__}.{type(backend).__name__}".lower()
    if "plaintext" in backend_id:
        return True

    priority: object = getattr(backend, "priority", 0)
    return isinstance(priority, (int, float)) and priority <= 0


def _map_keyring_error(exc: keyring.errors.KeyringError) -> KeychainError:
    if isinstance(exc, keyring.errors.NoKeyringError):
        return KeychainError(
            "No secure OS keychain backend is available. "
            "Install or enable a system keychain (such as Secret Service or KWallet) "
            "and try again."
        )
    if isinstance(exc, keyring.errors.KeyringLocked):
        return KeychainError(
            "Jinn could not access your OS keychain because it is locked. "
            "Unlock your system keychain and try again."
        )
    return KeychainError()


class LocalOSAdapter:
    """Production OSAdapter using native keyring, pathlib, and OS child cleanup."""

    def __init__(
        self,
        *,
        config: BackendConfig = DEFAULT_CONFIG,
        service_name: str = KEYCHAIN_SERVICE_NAME,
        keyring_client: KeyringClientProtocol | None = None,
        secret_registry: SecretRegistry | None = None,
    ) -> None:
        self._config = config
        self._service_name = service_name
        self._keyring: KeyringClientProtocol = (
            keyring if keyring_client is None else keyring_client
        )
        self._secret_registry = secret_registry
        self._lock = threading.Lock()
        self._children: list[ManagedChildProcess] = []
        self._windows_job: _JobControllerProtocol | None = (
            _WindowsJobController() if sys.platform == "win32" else None
        )

    def __enter__(self) -> LocalOSAdapter:
        """Enter context manager."""
        return self

    def __exit__(self, *_exc: object) -> None:
        """Clean up child processes and OS handles on context exit."""
        self.close()

    def _require_secure_keyring(self) -> None:
        try:
            backend = self._keyring.get_keyring()
        except keyring.errors.KeyringError as exc:
            logger.error(
                "Keychain backend initialization failed (%s).",
                type(exc).__name__,
            )
            raise _map_keyring_error(exc) from exc

        if _is_insecure_keyring_backend(backend):
            logger.error(
                "Rejected insecure or unavailable keyring backend (%s).",
                type(backend).__name__,
            )
            raise KeychainError(
                "No secure OS keychain backend is active (refusing plaintext or "
                "unavailable fallback). Unlock or configure your OS keychain and try again."
            )

    def save_api_key(self, provider_id: str, api_key: str) -> None:
        """Save an API key for the given provider in the OS keychain."""
        normalized_provider = _normalize_provider_id(provider_id)
        if not api_key or not api_key.strip():
            raise ValueError("api_key must not be empty.")

        self._require_secure_keyring()
        if self._secret_registry is not None:
            self._secret_registry.register(api_key)

        try:
            self._keyring.set_password(
                self._service_name,
                normalized_provider,
                api_key,
            )
        except keyring.errors.KeyringError as exc:
            logger.error(
                "Failed to save API key for provider=%s (%s).",
                normalized_provider,
                type(exc).__name__,
            )
            raise _map_keyring_error(exc) from exc

        logger.info(
            "Saved API key in OS keychain for provider=%s.", normalized_provider
        )

    def get_api_key(self, provider_id: str) -> str | None:
        """Read the stored API key for the given provider, or None if missing."""
        normalized_provider = _normalize_provider_id(provider_id)
        self._require_secure_keyring()

        try:
            api_key = self._keyring.get_password(
                self._service_name,
                normalized_provider,
            )
        except keyring.errors.KeyringError as exc:
            logger.error(
                "Failed to read API key for provider=%s (%s).",
                normalized_provider,
                type(exc).__name__,
            )
            raise _map_keyring_error(exc) from exc

        if api_key and self._secret_registry is not None:
            self._secret_registry.register(api_key)
        return api_key

    def delete_api_key(self, provider_id: str) -> None:
        """Delete the stored API key for the given provider if present."""
        normalized_provider = _normalize_provider_id(provider_id)
        self._require_secure_keyring()

        try:
            self._keyring.delete_password(self._service_name, normalized_provider)
        except keyring.errors.PasswordDeleteError:
            return
        except keyring.errors.KeyringError as exc:
            logger.error(
                "Failed to delete API key for provider=%s (%s).",
                normalized_provider,
                type(exc).__name__,
            )
            raise _map_keyring_error(exc) from exc

        logger.info(
            "Deleted API key from OS keychain for provider=%s.",
            normalized_provider,
        )

    def get_app_data_path(self) -> Path:
        """Resolve and create the platform-standard Jinn app-data directory."""
        if sys.platform == "win32":
            appdata = os.environ.get("APPDATA", "").strip()
            base_dir = Path(appdata) if appdata else Path.home() / "AppData" / "Roaming"
            app_dir = base_dir / APP_DATA_DIR_NAME_WINDOWS
        elif sys.platform == "darwin":
            app_dir = (
                Path.home()
                / "Library"
                / "Application Support"
                / APP_DATA_DIR_NAME_MACOS
            )
        else:
            xdg_data_home = os.environ.get("XDG_DATA_HOME", "").strip()
            xdg_path = Path(xdg_data_home) if xdg_data_home else None
            base_dir = (
                xdg_path
                if xdg_path is not None and xdg_path.is_absolute()
                else Path.home() / ".local" / "share"
            )
            app_dir = base_dir / APP_DATA_DIR_NAME_LINUX

        app_dir.mkdir(parents=True, exist_ok=True)
        return app_dir

    def harden_private_file(self, path: Path) -> None:
        """Restrict file permissions to the current user on POSIX systems."""
        if sys.platform != "win32":
            os.chmod(path, _POSIX_PRIVATE_FILE_MODE)

    def spawn_child_process(
        self,
        args: Sequence[str],
        *,
        cwd: Path | None = None,
        env: Mapping[str, str] | None = None,
        stdin_pipe: bool = False,
        stdout_pipe: bool = False,
        stderr_pipe: bool = False,
    ) -> ManagedChildProcess:
        """Spawn a tracked child process isolated from backend stdout."""
        if not args:
            raise ValueError("args must contain at least the executable path.")

        stdin_target = subprocess.PIPE if stdin_pipe else subprocess.DEVNULL
        stdout_target = subprocess.PIPE if stdout_pipe else subprocess.DEVNULL
        stderr_target = subprocess.PIPE if stderr_pipe else subprocess.DEVNULL
        arg_list = list(args)
        env_dict = dict(env) if env is not None else None

        with self._lock:
            self._prune_finished_locked()

            if sys.platform == "win32":
                assert self._windows_job is not None
                self._windows_job.ensure_job()
                process = subprocess.Popen(
                    arg_list,
                    cwd=cwd,
                    env=env_dict,
                    stdin=stdin_target,
                    stdout=stdout_target,
                    stderr=stderr_target,
                    creationflags=subprocess.CREATE_NO_WINDOW,
                )
                assigned = self._windows_job.assign_pid(process.pid)
                if not assigned and process.poll() is None:
                    process.terminate()
                    try:
                        process.wait(
                            timeout=self._config.child_process_terminate_timeout_seconds
                        )
                    except subprocess.TimeoutExpired:
                        process.kill()
                        process.wait()
                    raise OSError(
                        "Failed to assign child process to Windows Job Object."
                    )
            else:
                process = subprocess.Popen(
                    arg_list,
                    cwd=cwd,
                    env=env_dict,
                    stdin=stdin_target,
                    stdout=stdout_target,
                    stderr=stderr_target,
                    start_new_session=True,
                )

            managed = ManagedChildProcess(process)
            self._children.append(managed)
            logger.info("Spawned managed child process pid=%s.", managed.pid)
            return managed

    def terminate_child_processes(
        self, *, timeout_seconds: float | None = None
    ) -> None:
        """Terminate all tracked child processes and reap them cleanly."""
        timeout = (
            self._config.child_process_terminate_timeout_seconds
            if timeout_seconds is None
            else timeout_seconds
        )
        with self._lock:
            active = [child for child in self._children if child.poll() is None]

        if not active:
            with self._lock:
                self._prune_finished_locked()
            return

        for child in active:
            self._terminate_single_child(child)

        deadline = time.monotonic() + max(0.0, timeout)
        for child in active:
            if child.poll() is not None:
                continue
            remaining = max(0.0, deadline - time.monotonic())
            try:
                child.wait(timeout=remaining)
            except subprocess.TimeoutExpired:
                self._kill_single_child(child)
                child.wait()

        with self._lock:
            self._prune_finished_locked()

    def close(self) -> None:
        """Terminate all managed child processes and close OS orphan-prevention handles."""
        self.terminate_child_processes()
        if sys.platform == "win32" and self._windows_job is not None:
            with self._lock:
                self._windows_job.close()

    def _prune_finished_locked(self) -> None:
        self._children = [child for child in self._children if child.poll() is None]

    def _terminate_single_child(self, child: ManagedChildProcess) -> None:
        if sys.platform != "win32":
            try:
                os.killpg(child.pid, signal.SIGTERM)
                return
            except ProcessLookupError:
                return
            except PermissionError:
                pass
        try:
            child.terminate()
        except OSError:
            pass

    def _kill_single_child(self, child: ManagedChildProcess) -> None:
        if sys.platform != "win32":
            try:
                os.killpg(child.pid, signal.SIGKILL)
                return
            except ProcessLookupError:
                return
            except PermissionError:
                pass
        try:
            child.kill()
        except OSError:
            pass
