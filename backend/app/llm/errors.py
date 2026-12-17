"""Errors raised by the LLM layer."""

from __future__ import annotations

from datetime import datetime


class LLMError(Exception):
    """Base class for LLM failures."""


class PromptTooLargeError(LLMError):
    """Prompt plus maximum output would exceed the per-call token budget. Callers must trim
    lower-ranked evidence before calling."""


class QuotaExhaustedError(LLMError):
    """The daily quota for a model is used up. Work must wait until `resume_at`."""

    def __init__(self, model: str, resume_at: datetime, reason: str) -> None:
        super().__init__(
            f"Groq daily quota for {model} is used up ({reason}); resumes at "
            f"{resume_at.isoformat()}"
        )
        self.model = model
        self.resume_at = resume_at
        self.reason = reason


class LLMOutputInvalidError(LLMError):
    """The model's answer failed validation twice (the call was retried once)."""


class LLMTransportError(LLMError):
    """The API could not be reached or returned an unexpected error."""


class OutputRejectedError(LLMError):
    """The API rejected the model's output (HTTP 400 json_validate_failed)."""


class RateLimitedError(LLMError):
    """HTTP 429 from the API (raised by transports, handled inside LLMClient)."""

    def __init__(self, message: str, retry_after: float | None, daily: bool) -> None:
        super().__init__(message)
        self.retry_after = retry_after
        self.daily = daily
