"""Tests for backend config, constants, and friendly domain errors."""

from dataclasses import FrozenInstanceError

import pytest

from jinn.config import DEFAULT_CONFIG, BackendConfig
from jinn.constants import (
    DEFAULT_OPENAI_BASE_URL,
    DEFAULT_PROVIDER_ID,
    ErrorCode,
    ProviderFinishReason,
    RunOutcome,
    TurnStatus,
    WSMessageType,
)
from jinn.errors import (
    ERROR_MESSAGES,
    KeychainError,
    ProtocolError,
    ProviderError,
    StorageError,
    friendly_message_for,
)


def test_default_config_values_and_immutability() -> None:
    """BackendConfig uses documented defaults and cannot be mutated."""
    assert DEFAULT_CONFIG.default_provider_id == DEFAULT_PROVIDER_ID
    assert DEFAULT_CONFIG.default_base_url == DEFAULT_OPENAI_BASE_URL
    assert DEFAULT_CONFIG.default_model is None
    assert DEFAULT_CONFIG.llm_max_retries == 0
    assert (
        DEFAULT_CONFIG.llm_read_timeout_seconds
        > DEFAULT_CONFIG.llm_connect_timeout_seconds
    )

    custom = BackendConfig(auth_timeout_seconds=0.5)
    assert custom.auth_timeout_seconds == 0.5
    attr_name = "auth_timeout_seconds"
    with pytest.raises(FrozenInstanceError):
        setattr(custom, attr_name, 1.0)


def test_every_error_code_has_friendly_message() -> None:
    """Every ErrorCode maps to a clear, two-part friendly message with no internals."""
    assert set(ERROR_MESSAGES.keys()) == set(ErrorCode)

    for code in ErrorCode:
        message = friendly_message_for(code)
        assert message
        assert "." in message
        assert "Traceback" not in message
        assert "Exception" not in message


def test_protocol_and_state_enums_match_wire_strings() -> None:
    """Enum string values match documented protocol and state strings."""
    assert WSMessageType.AUTH == "auth"
    assert WSMessageType.CHAT_SEND == "chat.send"
    assert WSMessageType.CHAT_CANCEL == "chat.cancel"
    assert WSMessageType.KEY_SAVE == "key.save"
    assert WSMessageType.KEY_STATUS_GET == "key.status_get"
    assert WSMessageType.AUTH_OK == "auth.ok"
    assert WSMessageType.CHAT_DELTA == "chat.delta"
    assert WSMessageType.CHAT_DONE == "chat.done"
    assert WSMessageType.KEY_STATUS == "key.status"
    assert WSMessageType.ERROR == "error"

    assert set(ProviderFinishReason) == {"stop", "tool_calls", "length"}
    assert set(RunOutcome) == {"completed", "truncated", "cancelled"}
    assert set(TurnStatus) == {"completed", "truncated", "cancelled", "failed"}


def test_domain_exceptions_preserve_friendly_messages_and_codes() -> None:
    """Domain exceptions store user-friendly text and optional ErrorCode."""
    keychain_err = KeychainError()
    assert keychain_err.error_code == ErrorCode.KEYCHAIN_ERROR
    assert keychain_err.user_message == friendly_message_for(ErrorCode.KEYCHAIN_ERROR)

    storage_err = StorageError()
    assert storage_err.error_code is None
    assert "settings" in storage_err.user_message.lower()

    provider_err = ProviderError(ErrorCode.AUTH_FAILED, status_code=401)
    assert provider_err.error_code == ErrorCode.AUTH_FAILED
    assert provider_err.status_code == 401
    assert provider_err.user_message == friendly_message_for(ErrorCode.AUTH_FAILED)

    protocol_err = ProtocolError(ErrorCode.BUSY)
    assert protocol_err.error_code == ErrorCode.BUSY
    assert protocol_err.user_message == friendly_message_for(ErrorCode.BUSY)
