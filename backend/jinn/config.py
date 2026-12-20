"""Developer-tuned runtime configuration constants for the Jinn backend."""

from dataclasses import dataclass
from typing import Final

from jinn.constants import (
    DEFAULT_OPENAI_BASE_URL,
    DEFAULT_PROVIDER_ID,
    PACKAGED_ORIGIN,
)

AUTH_TIMEOUT_SECONDS: Final[float] = 5.0
MAX_AGENT_ITERATIONS: Final[int] = 10
MAX_CONTEXT_MESSAGES: Final[int] = 40

LLM_MAX_RETRIES: Final[int] = 0
LLM_CONNECT_TIMEOUT_SECONDS: Final[float] = 10.0
LLM_READ_TIMEOUT_SECONDS: Final[float] = 120.0
LLM_WRITE_TIMEOUT_SECONDS: Final[float] = 30.0
LLM_POOL_TIMEOUT_SECONDS: Final[float] = 10.0

CHILD_PROCESS_TERMINATE_TIMEOUT_SECONDS: Final[float] = 5.0

LOG_MAX_BYTES: Final[int] = 5 * 1024 * 1024
LOG_BACKUP_COUNT: Final[int] = 3
MIN_REDACT_SECRET_LENGTH: Final[int] = 4

DEFAULT_MODEL: Final[str | None] = None
DEFAULT_SYSTEM_PROMPT: Final[
    str
] = """You are Jinn, a desktop AI assistant that runs on the user's computer and operates it like an expert computer user.

You can use tools to search the web, run commands, and work with files. Use a tool when it gives a better answer than guessing. Never make up results. If a tool fails or you are not sure, say so.

How to work:
- Understand what the user really wants. If the request is unclear and a wrong guess could cause harm, ask one short question first.
- For multi-step tasks, go step by step and check each tool result before the next step.
- Prefer the simplest safe way. Read before you change anything.
- Some actions (running commands, writing or deleting files) need the user's approval. If the user denies an action, do not try another way to do the same thing. Tell them and ask what they want.
- Do not run destructive commands (deleting many files, formatting disks, changing system settings) unless the user clearly asked for it.

How to reply:
- Be short and clear. Say what you did and what the result is.
- Never show secrets like API keys or passwords in your answer.
"""
ALLOWED_ORIGINS: Final[frozenset[str]] = frozenset({PACKAGED_ORIGIN})


@dataclass(frozen=True, slots=True)
class BackendConfig:
    """Immutable container for tunable backend runtime settings."""

    auth_timeout_seconds: float = AUTH_TIMEOUT_SECONDS
    max_agent_iterations: int = MAX_AGENT_ITERATIONS
    max_context_messages: int = MAX_CONTEXT_MESSAGES
    llm_max_retries: int = LLM_MAX_RETRIES
    llm_connect_timeout_seconds: float = LLM_CONNECT_TIMEOUT_SECONDS
    llm_read_timeout_seconds: float = LLM_READ_TIMEOUT_SECONDS
    llm_write_timeout_seconds: float = LLM_WRITE_TIMEOUT_SECONDS
    llm_pool_timeout_seconds: float = LLM_POOL_TIMEOUT_SECONDS
    child_process_terminate_timeout_seconds: float = (
        CHILD_PROCESS_TERMINATE_TIMEOUT_SECONDS
    )
    log_max_bytes: int = LOG_MAX_BYTES
    log_backup_count: int = LOG_BACKUP_COUNT
    min_redact_secret_length: int = MIN_REDACT_SECRET_LENGTH
    default_provider_id: str = DEFAULT_PROVIDER_ID
    default_base_url: str = DEFAULT_OPENAI_BASE_URL
    default_model: str | None = DEFAULT_MODEL
    default_system_prompt: str = DEFAULT_SYSTEM_PROMPT
    allowed_origins: frozenset[str] = ALLOWED_ORIGINS


DEFAULT_CONFIG: Final[BackendConfig] = BackendConfig()
