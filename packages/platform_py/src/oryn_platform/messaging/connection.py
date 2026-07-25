"""Bounded, reconnecting aio-pika connection management."""

from dataclasses import dataclass

import aio_pika
from aio_pika.abc import AbstractRobustConnection
from tenacity import (
    AsyncRetrying,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential_jitter,
)


@dataclass(frozen=True, slots=True)
class RabbitConnectionSettings:
    url: str
    startup_attempts: int = 8
    connect_timeout_seconds: float = 5.0
    retry_max_seconds: float = 15.0


class RabbitConnection:
    def __init__(self, settings: RabbitConnectionSettings) -> None:
        self.settings = settings
        self._connection: AbstractRobustConnection | None = None

    async def connect(self) -> AbstractRobustConnection:
        if self._connection is not None and not self._connection.is_closed:
            return self._connection
        retrying = AsyncRetrying(
            stop=stop_after_attempt(self.settings.startup_attempts),
            wait=wait_exponential_jitter(initial=0.25, max=self.settings.retry_max_seconds),
            retry=retry_if_exception_type(Exception),
            reraise=True,
        )
        async for attempt in retrying:
            with attempt:
                self._connection = await aio_pika.connect_robust(
                    self.settings.url,
                    timeout=self.settings.connect_timeout_seconds,
                )
        if self._connection is None:
            raise RuntimeError("RabbitMQ connection retry completed without a connection")
        return self._connection

    async def close(self) -> None:
        if self._connection is not None and not self._connection.is_closed:
            await self._connection.close()
