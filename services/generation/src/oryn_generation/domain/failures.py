"""
Stable failure codes and error classification for the Generation Service (P2-04).

Error classes map to retry/fallback behaviors:
  INVALID_INPUT     — Fail without retry
  AUTH              — Record attempt, immediately try fallback
  RATE_LIMITED      — One bounded retry-after (if within deadline), then fallback
  TRANSIENT         — One bounded retry with jitter, then fallback
  CONTENT_POLICY    — Fail safely; do not repeat identical prompt
  ASYNC_TIMEOUT     — Poll known job ID; do not submit duplicate
  BUDGET_EXCEEDED   — Stop before dispatch
  DEADLINE_EXCEEDED — Stop before dispatch
"""

from __future__ import annotations

from enum import Enum


class ErrorClass(str, Enum):
    INVALID_INPUT = "INVALID_INPUT"
    AUTH = "AUTH"
    RATE_LIMITED = "RATE_LIMITED"
    TRANSIENT = "TRANSIENT"
    CONTENT_POLICY = "CONTENT_POLICY"
    ASYNC_TIMEOUT = "ASYNC_TIMEOUT"
    BUDGET_EXCEEDED = "BUDGET_EXCEEDED"
    DEADLINE_EXCEEDED = "DEADLINE_EXCEEDED"
    UNKNOWN = "UNKNOWN"


# Mapping from error class to retry strategy
SHOULD_RETRY: dict[ErrorClass, bool] = {
    ErrorClass.INVALID_INPUT: False,
    ErrorClass.AUTH: False,  # go to fallback immediately
    ErrorClass.RATE_LIMITED: True,  # one bounded retry-after
    ErrorClass.TRANSIENT: True,  # one bounded retry with jitter
    ErrorClass.CONTENT_POLICY: False,
    ErrorClass.ASYNC_TIMEOUT: False,  # poll; don't resubmit
    ErrorClass.BUDGET_EXCEEDED: False,
    ErrorClass.DEADLINE_EXCEEDED: False,
    ErrorClass.UNKNOWN: False,
}

SHOULD_FALLBACK: dict[ErrorClass, bool] = {
    ErrorClass.INVALID_INPUT: False,
    ErrorClass.AUTH: True,
    ErrorClass.RATE_LIMITED: True,
    ErrorClass.TRANSIENT: True,
    ErrorClass.CONTENT_POLICY: False,
    ErrorClass.ASYNC_TIMEOUT: False,
    ErrorClass.BUDGET_EXCEEDED: False,
    ErrorClass.DEADLINE_EXCEEDED: False,
    ErrorClass.UNKNOWN: True,
}


class ProviderError(Exception):
    """Raised by provider adapters to signal an error with a known class."""

    def __init__(
        self, error_class: ErrorClass, message: str, retry_after_seconds: int | None = None
    ):
        super().__init__(message)
        self.error_class = error_class
        self.retry_after_seconds = retry_after_seconds


class BudgetExceededError(Exception):
    """Raised when remaining budget would be exceeded."""


class DeadlineExceededError(Exception):
    """Raised when the run deadline has passed."""


def classify_http_error(status_code: int, body: str = "") -> ErrorClass:
    """
    Classify an HTTP error response from a provider.
    Returns a safe ErrorClass without leaking response body.
    """
    if status_code == 401 or status_code == 403:
        return ErrorClass.AUTH
    if status_code == 429:
        return ErrorClass.RATE_LIMITED
    if status_code == 400:
        # Check for content policy signals (no body leakage)
        if "content" in body.lower() and "policy" in body.lower():
            return ErrorClass.CONTENT_POLICY
        return ErrorClass.INVALID_INPUT
    if status_code == 422:
        return ErrorClass.INVALID_INPUT
    if status_code >= 500:
        return ErrorClass.TRANSIENT
    return ErrorClass.UNKNOWN
