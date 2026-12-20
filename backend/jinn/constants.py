"""Shared protocol, error, provider, and storage constants for Jinn."""

from enum import StrEnum
from typing import Final


class WSMessageType(StrEnum):
    """WebSocket frame message types exchanged between the UI and backend."""

    AUTH = "auth"
    CHAT_SEND = "chat.send"
    CHAT_CANCEL = "chat.cancel"
    KEY_SAVE = "key.save"
    KEY_STATUS_GET = "key.status_get"

    AUTH_OK = "auth.ok"
    CHAT_DELTA = "chat.delta"
    CHAT_DONE = "chat.done"
    KEY_STATUS = "key.status"
    ERROR = "error"


class ErrorCode(StrEnum):
    """Canonical WebSocket and domain error codes."""

    INVALID_MESSAGE = "INVALID_MESSAGE"
    BUSY = "BUSY"
    KEY_MISSING = "KEY_MISSING"
    AUTH_FAILED = "AUTH_FAILED"
    ACCESS_DENIED = "ACCESS_DENIED"
    MODEL_NOT_FOUND = "MODEL_NOT_FOUND"
    CONTEXT_TOO_LONG = "CONTEXT_TOO_LONG"
    INVALID_REQUEST = "INVALID_REQUEST"
    QUOTA_EXCEEDED = "QUOTA_EXCEEDED"
    RATE_LIMITED = "RATE_LIMITED"
    PROVIDER_UNREACHABLE = "PROVIDER_UNREACHABLE"
    PROVIDER_TIMEOUT = "PROVIDER_TIMEOUT"
    PROVIDER_ERROR = "PROVIDER_ERROR"
    MAX_ITERATIONS_REACHED = "MAX_ITERATIONS_REACHED"
    KEYCHAIN_ERROR = "KEYCHAIN_ERROR"


class ProviderFinishReason(StrEnum):
    """Normalized finish reasons emitted by an LLMProvider turn."""

    STOP = "stop"
    TOOL_CALLS = "tool_calls"
    LENGTH = "length"


class RunOutcome(StrEnum):
    """Terminal outcomes reported by the agent loop to transport."""

    COMPLETED = "completed"
    TRUNCATED = "truncated"
    CANCELLED = "cancelled"


class TurnStatus(StrEnum):
    """Persistence and display status for stored assistant turns."""

    COMPLETED = "completed"
    TRUNCATED = "truncated"
    CANCELLED = "cancelled"
    FAILED = "failed"


KEYCHAIN_SERVICE_NAME: Final[str] = "jinn"

SETTINGS_FILENAME: Final[str] = "settings.json"
SETTINGS_SCHEMA_VERSION: Final[int] = 1

LOGS_DIR_NAME: Final[str] = "logs"
LOG_FILENAME: Final[str] = "jinn.log"
LOGGER_NAME: Final[str] = "jinn"

APP_DATA_DIR_NAME_WINDOWS: Final[str] = "Jinn"
APP_DATA_DIR_NAME_MACOS: Final[str] = "Jinn"
APP_DATA_DIR_NAME_LINUX: Final[str] = "jinn"

DEFAULT_PROVIDER_ID: Final[str] = "openai"
DEFAULT_OPENAI_BASE_URL: Final[str] = "https://api.openai.com/v1"
OLLAMA_PROVIDER_ID: Final[str] = "ollama"
DEFAULT_OLLAMA_BASE_URL: Final[str] = "http://localhost:11434/v1"
DEFAULT_CHAT_ID: Final[str] = "default"

PACKAGED_ORIGIN: Final[str] = "app://jinn"
LOCALHOST_HOSTNAMES: Final[frozenset[str]] = frozenset({"localhost", "127.0.0.1"})
ALLOWED_REMOTE_URL_SCHEME: Final[str] = "https"
ALLOWED_LOCAL_URL_SCHEME: Final[str] = "http"

REDACTED_PLACEHOLDER: Final[str] = "[REDACTED]"
