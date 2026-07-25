"""The frozen Oryn RabbitMQ v1 topology."""

from dataclasses import dataclass

from aio_pika import ExchangeType
from aio_pika.abc import AbstractChannel, AbstractExchange, AbstractQueue
from aiormq.abc import FieldTable

EVENTS_EXCHANGE = "oryn.events"
COMMANDS_EXCHANGE = "oryn.commands"
DLX_EXCHANGE = "oryn.dlx"


@dataclass(frozen=True, slots=True)
class QueueBinding:
    queue: str
    routing_key: str
    prefetch: int = 16


COMMAND_BINDINGS = (
    QueueBinding("oryn.commands.generation.script", "generation.script"),
    QueueBinding("oryn.commands.generation.image", "generation.image", prefetch=1),
    QueueBinding("oryn.commands.generation.voice", "generation.voice"),
    QueueBinding("oryn.commands.generation.score", "generation.score"),
    QueueBinding("oryn.commands.generation.video", "generation.video", prefetch=1),
    QueueBinding("oryn.commands.assembly", "assembly", prefetch=1),
    QueueBinding("oryn.commands.provenance.prepare", "provenance.prepare"),
    QueueBinding("oryn.commands.provenance.finalize", "provenance.finalize"),
    QueueBinding("oryn.commands.delivery.publish", "delivery.publish"),
)

WORKFLOW_RESULT_TYPES = (
    "oryn.release.detected.v1",
    "oryn.generation.script.completed.v1",
    "oryn.generation.image.completed.v1",
    "oryn.generation.voice.completed.v1",
    "oryn.generation.score.completed.v1",
    "oryn.generation.video.completed.v1",
    "oryn.generation.script.failed.v1",
    "oryn.generation.image.failed.v1",
    "oryn.generation.voice.failed.v1",
    "oryn.generation.score.failed.v1",
    "oryn.generation.video.failed.v1",
    "oryn.assembly.completed.v1",
    "oryn.assembly.failed.v1",
    "oryn.provenance.prepared.v1",
    "oryn.provenance.prepare.failed.v1",
    "oryn.provenance.finalized.v1",
    "oryn.provenance.finalize.failed.v1",
    "oryn.publication.completed.v1",
    "oryn.publication.failed.v1",
    "oryn.notification.completed.v1",
)


@dataclass(slots=True)
class DeclaredTopology:
    events: AbstractExchange
    commands: AbstractExchange
    dlx: AbstractExchange
    queues: dict[str, AbstractQueue]


async def declare_topology(
    channel: AbstractChannel,
    *,
    workflow_queue: str = "oryn.events.workflow",
    owner_dlq: str = "oryn.dlq.platform",
) -> DeclaredTopology:
    events = await channel.declare_exchange(EVENTS_EXCHANGE, ExchangeType.TOPIC, durable=True)
    commands = await channel.declare_exchange(COMMANDS_EXCHANGE, ExchangeType.DIRECT, durable=True)
    dlx = await channel.declare_exchange(DLX_EXCHANGE, ExchangeType.TOPIC, durable=True)
    queues: dict[str, AbstractQueue] = {}
    queue_arguments: FieldTable = {"x-dead-letter-exchange": DLX_EXCHANGE}

    for binding in COMMAND_BINDINGS:
        queue = await channel.declare_queue(
            binding.queue,
            durable=True,
            arguments=queue_arguments,
        )
        await queue.bind(commands, routing_key=binding.routing_key)
        queues[binding.queue] = queue

    result_queue = await channel.declare_queue(
        workflow_queue,
        durable=True,
        arguments=queue_arguments,
    )
    for event_type in WORKFLOW_RESULT_TYPES:
        await result_queue.bind(events, routing_key=event_type)
    queues[workflow_queue] = result_queue

    dead_letter_queue = await channel.declare_queue(owner_dlq, durable=True)
    await dead_letter_queue.bind(dlx, routing_key="#")
    queues[owner_dlq] = dead_letter_queue
    return DeclaredTopology(events=events, commands=commands, dlx=dlx, queues=queues)
