"""Bounded delayed-retry calculations; never immediate hot requeue."""

import hashlib
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class RetryPolicy:
    max_attempts: int = 5
    initial_delay_seconds: float = 1.0
    maximum_delay_seconds: float = 60.0
    jitter_ratio: float = 0.2

    def __post_init__(self) -> None:
        if self.max_attempts < 1:
            raise ValueError("max_attempts must be positive")
        if self.initial_delay_seconds <= 0 or self.maximum_delay_seconds <= 0:
            raise ValueError("retry delays must be positive")
        if not 0 <= self.jitter_ratio <= 1:
            raise ValueError("jitter_ratio must be between 0 and 1")


def retry_delay_seconds(message_id: str, attempt: int, policy: RetryPolicy) -> float:
    if attempt < 1 or attempt >= policy.max_attempts:
        raise ValueError("attempt is not retryable under this policy")
    base = min(policy.initial_delay_seconds * (2 ** (attempt - 1)), policy.maximum_delay_seconds)
    digest = hashlib.sha256(f"{message_id}:{attempt}".encode()).digest()
    unit = int.from_bytes(digest[:8], "big") / (2**64 - 1)
    jitter = (unit * 2 - 1) * policy.jitter_ratio
    return float(max(0.001, base * (1 + jitter)))
