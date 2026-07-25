from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class DeliveryResult:
    accepted: bool
    attempt: int


class NotificationAdapter(Protocol):
    def send(self, publication_view: dict, idempotency_key: str) -> DeliveryResult: ...
