"""In-memory fake OSAdapter for unit and safety tests."""

from __future__ import annotations

import subprocess
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path

from jinn.errors import KeychainError
from jinn.logging_setup import SecretRegistry
from jinn.os_adapter import ManagedChildProcess


class FakeOSAdapter:
    """Test double implementing OSAdapter without touching OS keychain or real paths."""

    def __init__(
        self,
        app_data_path: Path,
        *,
        initial_keys: Mapping[str, str] | None = None,
        secret_registry: SecretRegistry | None = None,
    ) -> None:
        self._app_data_path = app_data_path
        self._keys: dict[str, str] = (
            dict(initial_keys) if initial_keys is not None else {}
        )
        self._secret_registry = secret_registry

        self.fail_on_save: KeychainError | None = None
        self.fail_on_get: KeychainError | None = None
        self.fail_on_delete: KeychainError | None = None
        self.fail_on_app_data: OSError | None = None

        self.saved_calls: list[tuple[str, str]] = []
        self.get_calls: list[str] = []
        self.deleted_calls: list[str] = []
        self.hardened_paths: list[Path] = []
        self.spawned_args: list[list[str]] = []
        self.terminate_calls: int = 0
        self.closed: bool = False
        self._children: list[ManagedChildProcess] = []

        if self._secret_registry is not None:
            for key in self._keys.values():
                self._secret_registry.register(key)

    def save_api_key(self, provider_id: str, api_key: str) -> None:
        """Record call and store key in memory unless scripted to fail."""
        normalized_provider = provider_id.strip()
        if not normalized_provider:
            raise ValueError("provider_id must not be empty.")
        if not api_key or not api_key.strip():
            raise ValueError("api_key must not be empty.")

        self.saved_calls.append((normalized_provider, api_key))
        if self._secret_registry is not None:
            self._secret_registry.register(api_key)
        if self.fail_on_save is not None:
            raise self.fail_on_save
        self._keys[normalized_provider] = api_key

    def get_api_key(self, provider_id: str) -> str | None:
        """Record call and return stored key unless scripted to fail."""
        normalized_provider = provider_id.strip()
        if not normalized_provider:
            raise ValueError("provider_id must not be empty.")

        self.get_calls.append(normalized_provider)
        if self.fail_on_get is not None:
            raise self.fail_on_get
        key = self._keys.get(normalized_provider)
        if key and self._secret_registry is not None:
            self._secret_registry.register(key)
        return key

    def delete_api_key(self, provider_id: str) -> None:
        """Record call and delete key unless scripted to fail."""
        normalized_provider = provider_id.strip()
        if not normalized_provider:
            raise ValueError("provider_id must not be empty.")

        self.deleted_calls.append(normalized_provider)
        if self.fail_on_delete is not None:
            raise self.fail_on_delete
        self._keys.pop(normalized_provider, None)

    def get_app_data_path(self) -> Path:
        """Ensure and return the isolated test app-data directory."""
        if self.fail_on_app_data is not None:
            raise self.fail_on_app_data
        self._app_data_path.mkdir(parents=True, exist_ok=True)
        return self._app_data_path

    def harden_private_file(self, path: Path) -> None:
        """Record file hardening calls without altering real permissions."""
        self.hardened_paths.append(path)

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
        """Spawn a tracked subprocess for fake-backed integration tests."""
        if not args:
            raise ValueError("args must contain at least the executable path.")
        arg_list = list(args)
        self.spawned_args.append(arg_list)
        process = subprocess.Popen(
            arg_list,
            cwd=cwd,
            env=dict(env) if env is not None else None,
            stdin=subprocess.PIPE if stdin_pipe else subprocess.DEVNULL,
            stdout=subprocess.PIPE if stdout_pipe else subprocess.DEVNULL,
            stderr=subprocess.PIPE if stderr_pipe else subprocess.DEVNULL,
            start_new_session=(sys.platform != "win32"),
        )
        managed = ManagedChildProcess(process)
        self._children.append(managed)
        return managed

    def terminate_child_processes(
        self, *, timeout_seconds: float | None = None
    ) -> None:
        """Terminate any spawned test child processes cleanly."""
        self.terminate_calls += 1
        wait_timeout = 2.0 if timeout_seconds is None else timeout_seconds
        for child in self._children:
            if child.poll() is None:
                child.terminate()
                try:
                    child.wait(timeout=wait_timeout)
                except subprocess.TimeoutExpired:
                    child.kill()
                    child.wait()

    def close(self) -> None:
        """Terminate children and mark fake adapter closed."""
        self.terminate_child_processes()
        self.closed = True
