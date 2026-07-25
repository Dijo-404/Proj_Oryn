from __future__ import annotations

import json
from urllib.request import Request, urlopen

from .base import DeliveryResult


class SlackNotifier:
    def __init__(self, webhook_url: str, timeout_seconds: float = 3) -> None:
        self._url, self._timeout = webhook_url, timeout_seconds

    def send(self, publication_view: dict, idempotency_key: str) -> DeliveryResult:
        body = {
            "text": f"Oryn published {publication_view['project_id']} {publication_view['tag_name']}. Verify: {publication_view['dashboard_url']}"
        }
        request = Request(
            self._url,
            data=json.dumps(body).encode(),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urlopen(request, timeout=self._timeout) as response:  # nosec B310: URL is operator configuration
            if not 200 <= response.status < 300:
                raise RuntimeError("Slack delivery was rejected")
        return DeliveryResult(accepted=True, attempt=1)
