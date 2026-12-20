"""Tests for OSAdapter (fake and local implementations) without touching real secrets."""

from __future__ import annotations

import ctypes
import os
import selectors
import signal
import subprocess
import sys
from pathlib import Path

import keyring.backends.fail
import keyring.backends.null
import keyring.errors
import pytest

from jinn.config import BackendConfig
from jinn.constants import ErrorCode
from jinn.errors import KeychainError, friendly_message_for
from jinn.logging_setup import SecretRegistry
from jinn.os_adapter import LocalOSAdapter, OSAdapter
from tests.fakes.os_adapter import FakeOSAdapter

FAKE_KEY = "FAKE-KEY-FOR-TESTS-999"


class _HealthyKeyringBackend:
    priority = 5


class _PlaintextKeyringBackend:
    priority = 1


_PlaintextKeyringBackend.__name__ = "PlaintextKeyring"


class _FakeKeyringClient:
    """In-memory fake matching KeyringClientProtocol for LocalOSAdapter unit tests."""

    def __init__(self, *, backend: object | None = None) -> None:
        self.backend: object = _HealthyKeyringBackend() if backend is None else backend
        self.passwords: dict[tuple[str, str], str] = {}
        self.get_keyring_error: keyring.errors.KeyringError | None = None
        self.set_error: keyring.errors.KeyringError | None = None
        self.get_error: keyring.errors.KeyringError | None = None
        self.delete_error: keyring.errors.KeyringError | None = None

    def get_keyring(self) -> object:
        if self.get_keyring_error is not None:
            raise self.get_keyring_error
        return self.backend

    def set_password(self, service_name: str, username: str, password: str) -> None:
        if self.set_error is not None:
            raise self.set_error
        self.passwords[(service_name, username)] = password

    def get_password(self, service_name: str, username: str) -> str | None:
        if self.get_error is not None:
            raise self.get_error
        return self.passwords.get((service_name, username))

    def delete_password(self, service_name: str, username: str) -> None:
        if self.delete_error is not None:
            raise self.delete_error
        if (service_name, username) not in self.passwords:
            raise keyring.errors.PasswordDeleteError("missing")
        del self.passwords[(service_name, username)]


def test_fake_os_adapter_keychain_and_scripted_failures(tmp_path: Path) -> None:
    """FakeOSAdapter stores keys in memory, records calls, and fails cleanly."""
    adapter: OSAdapter = FakeOSAdapter(tmp_path)
    fake = adapter
    assert isinstance(fake, FakeOSAdapter)

    assert fake.get_api_key("openai") is None
    fake.save_api_key("openai", FAKE_KEY)
    assert fake.get_api_key("openai") == FAKE_KEY
    fake.delete_api_key("openai")
    assert fake.get_api_key("openai") is None

    fake.fail_on_save = KeychainError()
    with pytest.raises(KeychainError) as save_exc:
        fake.save_api_key("openai", FAKE_KEY)
    assert save_exc.value.error_code == ErrorCode.KEYCHAIN_ERROR
    assert FAKE_KEY not in save_exc.value.user_message
    assert save_exc.value.user_message == friendly_message_for(ErrorCode.KEYCHAIN_ERROR)

    fake.fail_on_get = KeychainError("Keychain is locked. Unlock it and try again.")
    with pytest.raises(KeychainError) as get_exc:
        fake.get_api_key("openai")
    assert "locked" in get_exc.value.user_message.lower()

    fake.fail_on_delete = KeychainError()
    with pytest.raises(KeychainError):
        fake.delete_api_key("openai")


def test_local_os_adapter_keychain_round_trip_and_secret_registration() -> None:
    """LocalOSAdapter saves, reads, and deletes keys via keyring and registers secrets."""
    fake_keyring = _FakeKeyringClient()
    registry = SecretRegistry(min_secret_length=4)
    adapter = LocalOSAdapter(keyring_client=fake_keyring, secret_registry=registry)

    assert adapter.get_api_key("openai") is None
    adapter.save_api_key("openai", FAKE_KEY)
    assert adapter.get_api_key("openai") == FAKE_KEY
    assert FAKE_KEY not in registry.redact(f"leaked={FAKE_KEY}")

    adapter.delete_api_key("openai")
    assert adapter.get_api_key("openai") is None
    # Deleting an absent key stays idempotent.
    adapter.delete_api_key("openai")


def test_local_os_adapter_rejects_empty_inputs_without_leaking() -> None:
    """Empty provider IDs or API keys raise ValueError cleanly."""
    adapter = LocalOSAdapter(keyring_client=_FakeKeyringClient())
    with pytest.raises(ValueError):
        adapter.save_api_key("   ", FAKE_KEY)
    with pytest.raises(ValueError):
        adapter.save_api_key("openai", "   ")
    with pytest.raises(ValueError):
        adapter.get_api_key("")
    with pytest.raises(ValueError):
        adapter.delete_api_key("")


@pytest.mark.parametrize(
    "bad_backend",
    [
        keyring.backends.fail.Keyring(),
        keyring.backends.null.Keyring(),
        _PlaintextKeyringBackend(),
    ],
)
def test_local_os_adapter_rejects_insecure_or_missing_keyring_backends(
    bad_backend: object,
) -> None:
    """Fail, null, and plaintext keyring backends fail with friendly KeychainError."""
    fake_keyring = _FakeKeyringClient(backend=bad_backend)
    adapter = LocalOSAdapter(keyring_client=fake_keyring)

    with pytest.raises(KeychainError) as exc_info:
        adapter.save_api_key("openai", FAKE_KEY)
    assert "keychain" in exc_info.value.user_message.lower()
    assert FAKE_KEY not in exc_info.value.user_message


def test_local_os_adapter_maps_keyring_errors_to_friendly_keychain_errors() -> None:
    """Keyring exceptions map to friendly KeychainError without leaking secrets."""
    fake_keyring = _FakeKeyringClient()
    adapter = LocalOSAdapter(keyring_client=fake_keyring)

    fake_keyring.set_error = keyring.errors.KeyringLocked("locked")
    with pytest.raises(KeychainError) as locked_exc:
        adapter.save_api_key("openai", FAKE_KEY)
    assert "locked" in locked_exc.value.user_message.lower()
    assert FAKE_KEY not in locked_exc.value.user_message

    fake_keyring.set_error = None
    fake_keyring.get_error = keyring.errors.NoKeyringError("none")
    with pytest.raises(KeychainError) as no_keyring_exc:
        adapter.get_api_key("openai")
    assert "keychain" in no_keyring_exc.value.user_message.lower()

    fake_keyring.get_error = None
    fake_keyring.delete_error = keyring.errors.InitError("init failed")
    with pytest.raises(KeychainError) as init_exc:
        adapter.delete_api_key("openai")
    assert init_exc.value.error_code == ErrorCode.KEYCHAIN_ERROR


def test_local_os_adapter_resolves_windows_app_data_path(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """Windows app-data resolves %APPDATA%\\Jinn and falls back to home Roaming."""
    adapter = LocalOSAdapter(keyring_client=_FakeKeyringClient())
    monkeypatch.setattr(sys, "platform", "win32")

    roaming = tmp_path / "AppDataEnv"
    monkeypatch.setenv("APPDATA", str(roaming))
    path_with_env = adapter.get_app_data_path()
    assert path_with_env == roaming / "Jinn"
    assert path_with_env.is_dir()

    fake_home = tmp_path / "WinHome"
    monkeypatch.setenv("APPDATA", "")
    monkeypatch.setattr(Path, "home", classmethod(lambda _cls: fake_home))
    path_fallback = adapter.get_app_data_path()
    assert path_fallback == fake_home / "AppData" / "Roaming" / "Jinn"
    assert path_fallback.is_dir()


def test_local_os_adapter_resolves_macos_app_data_path(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """macOS app-data resolves ~/Library/Application Support/Jinn."""
    adapter = LocalOSAdapter(keyring_client=_FakeKeyringClient())
    monkeypatch.setattr(sys, "platform", "darwin")
    fake_home = tmp_path / "MacHome"
    monkeypatch.setattr(Path, "home", classmethod(lambda _cls: fake_home))

    path = adapter.get_app_data_path()
    assert path == fake_home / "Library" / "Application Support" / "Jinn"
    assert path.is_dir()


def test_local_os_adapter_resolves_linux_app_data_path(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """Linux app-data uses absolute $XDG_DATA_HOME/jinn or ~/.local/share/jinn."""
    adapter = LocalOSAdapter(keyring_client=_FakeKeyringClient())
    monkeypatch.setattr(sys, "platform", "linux")
    fake_home = tmp_path / "LinuxHome"
    monkeypatch.setattr(Path, "home", classmethod(lambda _cls: fake_home))

    xdg_dir = (tmp_path / "xdg_data").resolve()
    monkeypatch.setenv("XDG_DATA_HOME", str(xdg_dir))
    assert adapter.get_app_data_path() == xdg_dir / "jinn"

    # Relative XDG_DATA_HOME must be ignored per the XDG Base Directory spec.
    monkeypatch.setenv("XDG_DATA_HOME", "relative/path")
    fallback = adapter.get_app_data_path()
    assert fallback == fake_home / ".local" / "share" / "jinn"
    assert fallback.is_dir()


def test_child_process_never_inherits_backend_stdout(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Managed child processes write to DEVNULL by default instead of backend stdout."""
    with LocalOSAdapter(keyring_client=_FakeKeyringClient()) as adapter:
        child = adapter.spawn_child_process(
            [sys.executable, "-c", "print('CHILD_LEAK_TEST')"]
        )
        assert child.stdout is None
        exit_code = child.wait(timeout=5.0)
        assert exit_code == 0

    captured = capsys.readouterr()
    assert captured.out == ""


def test_terminate_child_processes_stops_running_child() -> None:
    """terminate_child_processes stops live tracked child processes cleanly."""
    config = BackendConfig(child_process_terminate_timeout_seconds=1.0)
    with LocalOSAdapter(config=config, keyring_client=_FakeKeyringClient()) as adapter:
        child = adapter.spawn_child_process(
            [sys.executable, "-c", "import time; time.sleep(30)"]
        )
        assert child.poll() is None

        adapter.terminate_child_processes(timeout_seconds=1.0)
        assert child.poll() is not None


def test_orphan_prevention_by_platform(tmp_path: Path) -> None:
    """Verify OS-specific orphan prevention terminates descendants cleanly."""
    if sys.platform == "win32":
        pid_file = tmp_path / "child.pid"
        parent_script = (
            "import os, pathlib, sys; "
            "from jinn.os_adapter import LocalOSAdapter; "
            "adapter = LocalOSAdapter(); "
            "child = adapter.spawn_child_process("
            "[sys.executable, '-c', 'import time; time.sleep(60)']); "
            f"pathlib.Path({repr(str(pid_file))}).write_text(str(child.pid), encoding='utf-8'); "
            "os._exit(0)"
        )

        backend_root = Path(__file__).resolve().parents[1]
        parent = subprocess.run(
            [sys.executable, "-c", parent_script],
            cwd=backend_root,
            capture_output=True,
            text=True,
            timeout=10.0,
            check=False,
        )
        assert parent.returncode == 0, parent.stderr
        child_pid = int(pid_file.read_text(encoding="utf-8").strip())

        # Synchronize directly on the child process handle via Win32 WaitForSingleObject.
        synchronize = 0x00100000
        wait_object_0 = 0x00000000
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        proc_handle = kernel32.OpenProcess(synchronize, False, child_pid)
        if proc_handle:
            try:
                wait_result = kernel32.WaitForSingleObject(proc_handle, 5000)
                assert wait_result == wait_object_0
            finally:
                kernel32.CloseHandle(proc_handle)
        return

    grandchild_script = (
        "import subprocess, sys, time; "
        "grandchild = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)']); "
        "print(grandchild.pid, flush=True); "
        "time.sleep(60)"
    )
    with LocalOSAdapter(keyring_client=_FakeKeyringClient()) as adapter:
        child = adapter.spawn_child_process(
            [sys.executable, "-c", grandchild_script],
            stdout_pipe=True,
        )
        assert child.stdout is not None
        grandchild_pid = int(child.stdout.readline().decode("utf-8").strip())

        adapter.terminate_child_processes(timeout_seconds=2.0)

        selector = selectors.DefaultSelector()
        selector.register(child.stdout, selectors.EVENT_READ)
        try:
            events = selector.select(timeout=5.0)
            assert events
            assert child.stdout.read() == b""
        finally:
            selector.close()
            child.stdout.close()

        with pytest.raises(ProcessLookupError):
            os.kill(grandchild_pid, signal.SIG_DFL)
