"""Tests for Settings validation, atomic persistence, and secret isolation."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from jinn.config import DEFAULT_CONFIG
from jinn.constants import SETTINGS_FILENAME, SETTINGS_SCHEMA_VERSION
from jinn.errors import StorageError
from jinn.logging_setup import SecretRegistry, configure_logging, shutdown_logging
from jinn.settings import Settings, SettingsStore
from tests.fakes.os_adapter import FakeOSAdapter

FAKE_API_KEY = "FAKE-SETTINGS-SAFETY-KEY-42"


def test_missing_settings_file_returns_defaults_without_creating_file(
    tmp_path: Path,
) -> None:
    """Loading before settings.json exists returns in-memory defaults only."""
    adapter = FakeOSAdapter(tmp_path)
    store = SettingsStore(adapter, config=DEFAULT_CONFIG)

    loaded = store.load()
    assert loaded == Settings(
        schema_version=SETTINGS_SCHEMA_VERSION,
        active_provider=DEFAULT_CONFIG.default_provider_id,
        active_model=DEFAULT_CONFIG.default_model,
        base_url_override=None,
    )
    assert not (tmp_path / SETTINGS_FILENAME).exists()


def test_settings_save_and_load_round_trip_cleanly(tmp_path: Path) -> None:
    """Saving settings writes UTF-8 JSON atomically and leaves no temp files."""
    adapter = FakeOSAdapter(tmp_path)
    store = SettingsStore(adapter)

    settings = Settings(
        active_provider="ollama",
        active_model="  llama-test  ",
        base_url_override="http://localhost:11434/v1",
    )
    saved = store.save(settings)
    assert saved.active_model == "llama-test"

    reloaded = store.load()
    assert reloaded == saved
    assert adapter.hardened_paths
    assert [p.name for p in tmp_path.iterdir()] == [SETTINGS_FILENAME]


@pytest.mark.parametrize(
    "valid_url",
    [
        None,
        "   ",
        "https://api.openai.com/v1",
        "https://custom.provider.example:8443/v1",
        "http://localhost:11434/v1",
        "http://127.0.0.1:8080/v1",
    ],
)
def test_settings_accepts_valid_base_url_overrides(valid_url: str | None) -> None:
    """Allowed https and local http URLs validate cleanly."""
    settings = Settings(base_url_override=valid_url)
    if valid_url is None or not valid_url.strip():
        assert settings.base_url_override is None
    else:
        assert settings.base_url_override == valid_url.strip()


@pytest.mark.parametrize(
    "bad_url",
    [
        "http://api.openai.com/v1",
        "http://localhost.evil.com/v1",
        "http://127.0.0.1.evil.com/v1",
        "http://0.0.0.0:11434/v1",
        "https://user:pass@api.openai.com/v1",
        "http://localhost@evil.com/v1",
        "https://api.openai.com/v1?token=1",
        "https://api.openai.com/v1#frag",
        "ftp://example.com/v1",
        "javascript:alert(1)",
        "https://:11434/v1",
        "http://localhost:99999/v1",
    ],
)
def test_settings_rejects_unsafe_base_url_overrides(bad_url: str) -> None:
    """Insecure schemes, non-local http hosts, credentials, and bad URLs fail."""
    with pytest.raises(ValueError):
        Settings(base_url_override=bad_url)


@pytest.mark.parametrize(
    "raw_payload",
    [
        "{not valid json",
        json.dumps({"schema_version": 999, "active_provider": "openai"}),
        json.dumps({"schema_version": 1, "active_provider": "   "}),
        json.dumps(
            {
                "schema_version": 1,
                "active_provider": "openai",
                "api_key": FAKE_API_KEY,
            }
        ),
    ],
)
def test_settings_load_raises_friendly_storage_error_on_invalid_file(
    tmp_path: Path,
    raw_payload: str,
) -> None:
    """Corrupt or schema-mismatched settings files raise a friendly StorageError."""
    adapter = FakeOSAdapter(tmp_path)
    store = SettingsStore(adapter)
    (tmp_path / SETTINGS_FILENAME).write_text(raw_payload, encoding="utf-8")

    with pytest.raises(StorageError) as exc_info:
        store.load()

    assert "settings" in exc_info.value.user_message.lower()
    assert FAKE_API_KEY not in exc_info.value.user_message


def test_settings_load_handles_invalid_utf8_bytes(tmp_path: Path) -> None:
    """Non-UTF-8 bytes in settings.json raise a friendly StorageError."""
    adapter = FakeOSAdapter(tmp_path)
    store = SettingsStore(adapter)
    (tmp_path / SETTINGS_FILENAME).write_bytes(b"\xff\xfe\x00\x00")

    with pytest.raises(StorageError) as exc_info:
        store.load()
    assert "settings" in exc_info.value.user_message.lower()


def test_atomic_save_failure_preserves_previous_settings_and_cleans_temp(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """An atomic replace failure removes temp files and preserves prior settings."""
    adapter = FakeOSAdapter(tmp_path)
    store = SettingsStore(adapter)

    initial = Settings(active_provider="openai", active_model="first-model")
    store.save(initial)

    def _fail_replace(_src: Path | str, _dst: Path | str) -> None:
        raise OSError("disk full")

    monkeypatch.setattr("jinn.settings.os.replace", _fail_replace)

    with pytest.raises(StorageError) as exc_info:
        store.save(Settings(active_provider="ollama", active_model="second-model"))
    assert "save" in exc_info.value.user_message.lower()

    assert [p.name for p in tmp_path.iterdir()] == [SETTINGS_FILENAME]
    assert store.load() == initial


def test_app_data_files_never_contain_saved_api_keys(tmp_path: Path) -> None:
    """Safety invariant: settings.json and logs contain zero saved API key strings."""
    registry = SecretRegistry(min_secret_length=4)
    adapter = FakeOSAdapter(tmp_path, secret_registry=registry)
    logger = configure_logging(
        DEFAULT_CONFIG,
        app_data_path=adapter.get_app_data_path(),
        secret_registry=registry,
    )
    try:
        adapter.save_api_key("openai", FAKE_API_KEY)
        store = SettingsStore(adapter)
        store.save(Settings(active_provider="openai", active_model="test-model"))
        logger.info("Checked key status for provider=openai")

        for file_path in tmp_path.rglob("*"):
            if file_path.is_file():
                content = file_path.read_text(encoding="utf-8")
                assert FAKE_API_KEY not in content
    finally:
        shutdown_logging()
