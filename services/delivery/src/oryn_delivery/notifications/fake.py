from .base import DeliveryResult


class FakeNotifier:
    def __init__(self) -> None:
        self.messages: list[tuple[dict, str]] = []

    def send(self, publication_view: dict, idempotency_key: str) -> DeliveryResult:
        if not any(key == idempotency_key for _, key in self.messages):
            self.messages.append((publication_view, idempotency_key))
        return DeliveryResult(accepted=True, attempt=1)
