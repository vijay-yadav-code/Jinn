"""Validated atomic settings persistence for Jinn."""

from __future__ import annotations

import json
import logging
import os
import tempfile
import threading
from pathlib import Path
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from jinn.config import DEFAULT_CONFIG, BackendConfig
from jinn.constants import (
    ALLOWED_LOCAL_URL_SCHEME,
    ALLOWED_REMOTE_URL_SCHEME,
    DEFAULT_PROVIDER_ID,
    LOCALHOST_HOSTNAMES,
    LOGGER_NAME,
    SETTINGS_FILENAME,
    SETTINGS_SCHEMA_VERSION,
)
from jinn.errors import StorageError
from jinn.os_adapter import OSAdapter

logger = logging.getLogger(f"{LOGGER_NAME}.settings")

_SETTINGS_JSON_INDENT = 2
_TEMP_FILE_PREFIX = ".settings."
_TEMP_FILE_SUFFIX = ".tmp"


def validate_base_url_override(value: str | None) -> str | None:
    """Validate an optional base URL override against Jinn's security rules.

    Allows only https:// URLs or http:// URLs targeting localhost or 127.0.0.1,
    and rejects embedded credentials, queries, fragments, and invalid hosts.
    """
    if value is None:
        return None

    stripped = value.strip()
    if not stripped:
        return None

    parsed = urlsplit(stripped)
    scheme = parsed.scheme.lower()
    if scheme not in {ALLOWED_REMOTE_URL_SCHEME, ALLOWED_LOCAL_URL_SCHEME}:
        raise ValueError(
            "base_url_override must use https:// or local http://localhost / http://127.0.0.1."
        )

    if parsed.username is not None or parsed.password is not None:
        raise ValueError("base_url_override must not contain embedded credentials.")

    if parsed.query or parsed.fragment:
        raise ValueError(
            "base_url_override must not contain a query string or fragment."
        )

    # Accessing .port validates numeric range (1..65535) and raises ValueError otherwise.
    _ = parsed.port

    hostname = (parsed.hostname or "").lower()
    if not hostname:
        raise ValueError("base_url_override must include a valid hostname.")

    if scheme == ALLOWED_LOCAL_URL_SCHEME and hostname not in LOCALHOST_HOSTNAMES:
        raise ValueError(
            "http:// base URLs are allowed only for localhost or 127.0.0.1."
        )

    return stripped


class Settings(BaseModel):
    """Typed boundary schema for Jinn's settings.json file."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    schema_version: int = Field(default=SETTINGS_SCHEMA_VERSION)
    active_provider: str = Field(default=DEFAULT_PROVIDER_ID)
    active_model: str | None = Field(default=None)
    base_url_override: str | None = Field(default=None)

    @field_validator("schema_version")
    @classmethod
    def _validate_schema_version(cls, value: int) -> int:
        if value != SETTINGS_SCHEMA_VERSION:
            raise ValueError(
                f"Unsupported settings schema_version: expected {SETTINGS_SCHEMA_VERSION}."
            )
        return value

    @field_validator("active_provider")
    @classmethod
    def _validate_active_provider(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("active_provider must not be empty.")
        return stripped

    @field_validator("active_model")
    @classmethod
    def _normalize_active_model(cls, value: str | None) -> str | None:
        if value is None:
            return None
        stripped = value.strip()
        return stripped or None

    @field_validator("base_url_override")
    @classmethod
    def _validate_base_url_override(cls, value: str | None) -> str | None:
        return validate_base_url_override(value)


class SettingsStore:
    """Reads and atomically writes validated settings.json inside app-data."""

    def __init__(
        self,
        os_adapter: OSAdapter,
        *,
        config: BackendConfig = DEFAULT_CONFIG,
    ) -> None:
        self._os_adapter = os_adapter
        self._config = config
        self._lock = threading.Lock()

    @property
    def settings_path(self) -> Path:
        """Return the resolved path to settings.json."""
        return self._os_adapter.get_app_data_path() / SETTINGS_FILENAME

    def default_settings(self) -> Settings:
        """Build default in-memory Settings from the injected BackendConfig."""
        return Settings(
            schema_version=SETTINGS_SCHEMA_VERSION,
            active_provider=self._config.default_provider_id,
            active_model=self._config.default_model,
            base_url_override=None,
        )

    def load(self) -> Settings:
        """Load and validate settings.json, returning defaults if the file is absent."""
        with self._lock:
            try:
                path = self.settings_path
            except OSError as exc:
                logger.error(
                    "Failed to resolve settings directory (%s).",
                    type(exc).__name__,
                )
                raise StorageError(
                    "Jinn could not access its application data folder. "
                    "Check folder permissions and try again."
                ) from exc

            if not path.exists():
                return self.default_settings()

            try:
                raw_text = path.read_text(encoding="utf-8")
                parsed = json.loads(raw_text)
                return Settings.model_validate(parsed)
            except (
                OSError,
                UnicodeDecodeError,
                json.JSONDecodeError,
                ValidationError,
            ) as exc:
                logger.error(
                    "Failed to load settings file (%s).",
                    type(exc).__name__,
                )
                raise StorageError(
                    "Jinn could not read or validate your settings file. "
                    "Fix or remove settings.json in your app-data folder and try again."
                ) from exc

    def save(self, settings: Settings) -> Settings:
        """Validate and atomically write settings.json without storing secrets."""
        try:
            validated = Settings.model_validate(settings)
        except ValidationError as exc:
            logger.error("Rejected invalid settings update (%s).", type(exc).__name__)
            raise StorageError(
                "Jinn could not save invalid settings values. "
                "Check your provider or base URL configuration and try again."
            ) from exc

        payload = (
            json.dumps(
                validated.model_dump(mode="json"),
                indent=_SETTINGS_JSON_INDENT,
            )
            + "\n"
        )

        with self._lock:
            temp_path: Path | None = None
            try:
                app_dir = self._os_adapter.get_app_data_path()
                target_path = app_dir / SETTINGS_FILENAME
                with tempfile.NamedTemporaryFile(
                    mode="w",
                    encoding="utf-8",
                    dir=app_dir,
                    prefix=_TEMP_FILE_PREFIX,
                    suffix=_TEMP_FILE_SUFFIX,
                    delete=False,
                ) as handle:
                    temp_path = Path(handle.name)
                    handle.write(payload)
                    handle.flush()
                    os.fsync(handle.fileno())

                self._os_adapter.harden_private_file(temp_path)
                os.replace(temp_path, target_path)
                temp_path = None
            except OSError as exc:
                logger.error(
                    "Failed to write settings file atomically (%s).",
                    type(exc).__name__,
                )
                raise StorageError(
                    "Jinn could not save your settings file. "
                    "Check folder permissions or available disk space and try again."
                ) from exc
            finally:
                if temp_path is not None:
                    temp_path.unlink(missing_ok=True)

        logger.info(
            "Saved settings for provider=%s.",
            validated.active_provider,
        )
        return validated
