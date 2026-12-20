"""Tests for technical logging stderr isolation, rotation, and secret redaction."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

from jinn.config import BackendConfig
from jinn.constants import LOG_FILENAME, LOGS_DIR_NAME, REDACTED_PLACEHOLDER
from jinn.logging_setup import SecretRegistry, configure_logging, shutdown_logging

FAKE_KEY = "FAKE-LOGGING-API-KEY-12345"
FAKE_KEY_PREFIX = "FAKE-LOGGING-API-KEY"
FAKE_TOKEN = "FAKE-SESSION-TOKEN-98765"


def test_logging_writes_only_to_stderr_never_stdout(
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    """Technical logging writes to stderr and jinn.log while keeping stdout empty."""
    created_files: list[Path] = []
    try:
        logger = configure_logging(
            app_data_path=tmp_path,
            on_log_file_created=created_files.append,
        )
        logger.info("Backend initialized cleanly.")

        captured = capsys.readouterr()
        assert captured.out == ""
        assert "Backend initialized cleanly." in captured.err

        log_file = tmp_path / LOGS_DIR_NAME / LOG_FILENAME
        assert created_files == [log_file]
        assert log_file.is_file()
        assert "Backend initialized cleanly." in log_file.read_text(encoding="utf-8")
    finally:
        shutdown_logging()


def test_logging_refuses_stdout_stream() -> None:
    """Configuring technical logging to write to sys.stdout raises ValueError."""
    with pytest.raises(ValueError, match="sys.stdout"):
        configure_logging(stderr_stream=sys.stdout)


def test_logging_redacts_registered_secrets_in_stderr_and_file(
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    """Registered API keys and session tokens are scrubbed from stderr and log files."""
    registry = SecretRegistry(min_secret_length=4)
    registry.register(FAKE_KEY_PREFIX)
    registry.register(FAKE_KEY)
    registry.register(FAKE_TOKEN)

    try:
        logger = configure_logging(
            app_data_path=tmp_path,
            secret_registry=registry,
        )
        logger.warning(
            "Diagnostic event key=%s token=%s",
            FAKE_KEY,
            FAKE_TOKEN,
        )
        try:
            raise RuntimeError(f"Upstream header Bearer {FAKE_KEY}")
        except RuntimeError:
            logger.exception("Failure while testing redaction")

        captured = capsys.readouterr()
        assert captured.out == ""
        assert FAKE_KEY not in captured.err
        assert FAKE_KEY_PREFIX not in captured.err
        assert FAKE_TOKEN not in captured.err
        assert REDACTED_PLACEHOLDER in captured.err

        log_text = (tmp_path / LOGS_DIR_NAME / LOG_FILENAME).read_text(encoding="utf-8")
        assert FAKE_KEY not in log_text
        assert FAKE_KEY_PREFIX not in log_text
        assert FAKE_TOKEN not in log_text
        assert REDACTED_PLACEHOLDER in log_text
    finally:
        shutdown_logging()


def test_logging_rotates_files_within_configured_limits(tmp_path: Path) -> None:
    """RotatingFileHandler rotates jinn.log once log_max_bytes is exceeded."""
    config = BackendConfig(log_max_bytes=200, log_backup_count=2)
    try:
        logger = configure_logging(config, app_data_path=tmp_path)
        for index in range(15):
            logger.info("Rotation test entry number=%02d payload=abcdefghij", index)

        log_dir = tmp_path / LOGS_DIR_NAME
        files = sorted(path.name for path in log_dir.iterdir())
        assert LOG_FILENAME in files
        assert f"{LOG_FILENAME}.1" in files
        assert len(files) <= config.log_backup_count + 1
    finally:
        shutdown_logging()
