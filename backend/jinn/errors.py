"""Domain exception classes and canonical user-facing error messages."""

from typing import Final

from jinn.constants import ErrorCode

ERROR_MESSAGES: Final[dict[ErrorCode, str]] = {
    ErrorCode.INVALID_MESSAGE: (
        "Jinn received an invalid message from the interface. "
        "Try the action again or restart the app."
    ),
    ErrorCode.BUSY: (
        "A response is already in progress. "
        "Wait for it to finish or stop it before sending another message."
    ),
    ErrorCode.KEY_MISSING: (
        "No API key is saved for this provider. "
        "Enter your API key in Settings to continue."
    ),
    ErrorCode.AUTH_FAILED: (
        "The API key was not accepted. Check your key in Settings and try again."
    ),
    ErrorCode.ACCESS_DENIED: (
        "Access to this model or endpoint was denied. "
        "Check your account permissions or provider settings."
    ),
    ErrorCode.MODEL_NOT_FOUND: (
        "The selected model was not found. "
        "Choose another model or verify it is available on your provider."
    ),
    ErrorCode.CONTEXT_TOO_LONG: (
        "This conversation is too long for the model's context limit. "
        "Start a new chat."
    ),
    ErrorCode.INVALID_REQUEST: (
        "The provider could not process this request. "
        "Check your model configuration and try again."
    ),
    ErrorCode.QUOTA_EXCEEDED: (
        "Your API quota has been reached. "
        "Check your provider billing or switch to another provider."
    ),
    ErrorCode.RATE_LIMITED: (
        "Too many requests were sent too quickly. Wait a moment and try again."
    ),
    ErrorCode.PROVIDER_UNREACHABLE: (
        "Jinn could not reach the AI provider. "
        "Check your internet connection or local provider and try again."
    ),
    ErrorCode.PROVIDER_TIMEOUT: (
        "The AI provider took too long to respond. Wait a moment and try again."
    ),
    ErrorCode.PROVIDER_ERROR: (
        "The AI provider encountered an error. Wait a moment and try again."
    ),
    ErrorCode.MAX_ITERATIONS_REACHED: (
        "Jinn stopped after reaching the maximum number of steps. "
        "Try breaking your request into smaller parts."
    ),
    ErrorCode.KEYCHAIN_ERROR: (
        "Jinn could not access your OS keychain. "
        "Unlock your system keychain and try again."
    ),
}

DEFAULT_STORAGE_ERROR_MESSAGE: Final[str] = (
    "Jinn could not read or save its local settings file. "
    "Check folder permissions or remove the damaged settings file and try again."
)


def friendly_message_for(code: ErrorCode) -> str:
    """Return the canonical user-facing error message for an ErrorCode."""
    return ERROR_MESSAGES[code]


class JinnError(Exception):
    """Base domain exception carrying a safe, user-facing message."""

    def __init__(
        self,
        user_message: str,
        *,
        error_code: ErrorCode | None = None,
    ) -> None:
        super().__init__(user_message)
        self.user_message = user_message
        self.error_code = error_code


class KeychainError(JinnError):
    """Raised when OS keychain storage is unavailable, locked, or rejects access."""

    def __init__(self, user_message: str | None = None) -> None:
        super().__init__(
            user_message or friendly_message_for(ErrorCode.KEYCHAIN_ERROR),
            error_code=ErrorCode.KEYCHAIN_ERROR,
        )


class StorageError(JinnError):
    """Raised when reading, validating, or writing local persistent storage fails."""

    def __init__(self, user_message: str | None = None) -> None:
        super().__init__(user_message or DEFAULT_STORAGE_ERROR_MESSAGE)


class ProviderError(JinnError):
    """Raised when an AI provider call fails with a mapped error code."""

    def __init__(
        self,
        error_code: ErrorCode,
        *,
        user_message: str | None = None,
        status_code: int | None = None,
    ) -> None:
        super().__init__(
            user_message or friendly_message_for(error_code),
            error_code=error_code,
        )
        self.status_code = status_code


class ProtocolError(JinnError):
    """Raised when a WebSocket handshake or message violates protocol rules."""

    def __init__(
        self,
        error_code: ErrorCode = ErrorCode.INVALID_MESSAGE,
        *,
        user_message: str | None = None,
    ) -> None:
        super().__init__(
            user_message or friendly_message_for(error_code),
            error_code=error_code,
        )
