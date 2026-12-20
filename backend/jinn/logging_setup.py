"""Technical logging configuration with stderr isolation, file rotation, and redaction."""

import logging
import sys
import threading
from collections.abc import Callable
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import TextIO

from jinn.config import DEFAULT_CONFIG, BackendConfig
from jinn.constants import (
    LOG_FILENAME,
    LOGGER_NAME,
    LOGS_DIR_NAME,
    REDACTED_PLACEHOLDER,
)

_LOG_FORMAT = "%(asctime)s %(levelname)s [%(name)s] %(message)s"


class SecretRegistry:
    """Thread-safe registry of sensitive runtime strings to redact from logs."""

    def __init__(self, *, min_secret_length: int) -> None:
        self._min_secret_length = min_secret_length
        self._lock = threading.Lock()
        self._secrets: set[str] = set()

    def register(self, secret: str | None) -> None:
        """Register a secret value so future log formatting masks it."""
        if secret is None:
            return
        if len(secret) < self._min_secret_length:
            return
        with self._lock:
            self._secrets.add(secret)

    def snapshot(self) -> tuple[str, ...]:
        """Return registered secrets ordered longest-first for safe replacement."""
        with self._lock:
            return tuple(sorted(self._secrets, key=len, reverse=True))

    def redact(self, text: str) -> str:
        """Replace any registered secret occurrences inside text."""
        if not text:
            return text
        redacted = text
        for secret in self.snapshot():
            if secret in redacted:
                redacted = redacted.replace(secret, REDACTED_PLACEHOLDER)
        return redacted


class SecretRedactingFormatter(logging.Formatter):
    """Formatter that scrubs registered secrets from formatted log lines."""

    def __init__(
        self,
        fmt: str,
        *,
        secret_registry: SecretRegistry,
    ) -> None:
        super().__init__(fmt=fmt)
        self._secret_registry = secret_registry

    def format(self, record: logging.LogRecord) -> str:
        """Format the log record and redact any registered secrets."""
        formatted = super().format(record)
        return self._secret_registry.redact(formatted)


def shutdown_logging(logger_name: str = LOGGER_NAME) -> None:
    """Close and detach all handlers on the target Jinn logger."""
    logger = logging.getLogger(logger_name)
    for handler in list(logger.handlers):
        logger.removeHandler(handler)
        handler.close()


def configure_logging(
    config: BackendConfig = DEFAULT_CONFIG,
    app_data_path: Path | None = None,
    *,
    secret_registry: SecretRegistry | None = None,
    stderr_stream: TextIO | None = None,
    level: int = logging.INFO,
    logger_name: str = LOGGER_NAME,
    on_log_file_created: Callable[[Path], None] | None = None,
) -> logging.Logger:
    """Configure technical logging to stderr and an optional rotating log file.

    Raises ValueError if stderr_stream points to sys.stdout, because stdout is
    reserved strictly for the backend startup readiness line.
    """
    target_stream = sys.stderr if stderr_stream is None else stderr_stream
    if target_stream is sys.stdout:
        raise ValueError("Technical logging must never write to sys.stdout.")

    registry = (
        SecretRegistry(min_secret_length=config.min_redact_secret_length)
        if secret_registry is None
        else secret_registry
    )
    formatter = SecretRedactingFormatter(_LOG_FORMAT, secret_registry=registry)

    shutdown_logging(logger_name)

    logger = logging.getLogger(logger_name)
    logger.setLevel(level)
    logger.propagate = False

    stderr_handler = logging.StreamHandler(target_stream)
    stderr_handler.setLevel(level)
    stderr_handler.setFormatter(formatter)
    logger.addHandler(stderr_handler)

    if app_data_path is not None:
        log_dir = app_data_path / LOGS_DIR_NAME
        log_dir.mkdir(parents=True, exist_ok=True)
        log_file = log_dir / LOG_FILENAME
        file_handler = RotatingFileHandler(
            log_file,
            maxBytes=config.log_max_bytes,
            backupCount=config.log_backup_count,
            encoding="utf-8",
        )
        file_handler.setLevel(level)
        file_handler.setFormatter(formatter)
        logger.addHandler(file_handler)
        if on_log_file_created is not None:
            on_log_file_created(log_file)

    return logger
