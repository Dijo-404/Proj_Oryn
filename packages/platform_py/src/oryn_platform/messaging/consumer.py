"""Manual-ack consumer that validates contracts before handler invocation."""

from collections.abc import Awaitable, Callable

from aio_pika.abc import AbstractIncomingMessage, AbstractQueue
from oryn_contracts import MessageEnvelope
from oryn_contracts.validation import validate_message
from oryn_contracts.values import StrictModel

MessageHandler = Callable[[MessageEnvelope, StrictModel], Awaitable[None]]
InvalidMessageHandler = Callable[[AbstractIncomingMessage, Exception], Awaitable[None]]


class ValidatingConsumer:
    def __init__(
        self,
        queue: AbstractQueue,
        handler: MessageHandler,
        *,
        invalid_handler: InvalidMessageHandler | None = None,
    ) -> None:
        self.queue = queue
        self.handler = handler
        self.invalid_handler = invalid_handler

    async def consume_one(self, incoming: AbstractIncomingMessage) -> None:
        try:
            envelope, payload = validate_message(incoming.body)
        except Exception as exc:
            if self.invalid_handler is not None:
                await self.invalid_handler(incoming, exc)
            await incoming.reject(requeue=False)
            return
        try:
            await self.handler(envelope, payload)
        except Exception:
            await incoming.reject(requeue=False)
            raise
        await incoming.ack()

    async def run(self) -> None:
        async with self.queue.iterator() as iterator:
            async for incoming in iterator:
                await self.consume_one(incoming)
