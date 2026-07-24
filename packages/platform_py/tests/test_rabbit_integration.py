import os
from typing import Any

import aio_pika
import pytest
from oryn_contracts import MessageEnvelope
from oryn_contracts.values import StrictModel

from oryn_platform.messaging.connection import RabbitConnection, RabbitConnectionSettings
from oryn_platform.messaging.consumer import ValidatingConsumer
from oryn_platform.messaging.publisher import AioPikaPublisher
from oryn_platform.messaging.topology import declare_topology

RABBITMQ_URL = os.getenv("ORYN_TEST_RABBITMQ_URL")

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(RABBITMQ_URL is None, reason="ORYN_TEST_RABBITMQ_URL is not set"),
]


def release_envelope() -> dict[str, Any]:
    return {
        "specversion": "1.0",
        "id": "01J00000000000000000000000",
        "type": "oryn.release.detected.v1",
        "source": "edge-service",
        "subject": "delivery/integration",
        "time": "2026-07-23T10:15:30.123Z",
        "datacontenttype": "application/json",
        "correlation_id": "integration",
        "causation_id": None,
        "traceparent": None,
        "attempt": 1,
        "data": {
            "project_id": "01900000-0000-7000-8000-000000000000",
            "delivery_id": "integration",
            "github_repository_id": 1,
            "repository_full_name": "owner/repository",
            "github_release_id": 2,
            "tag_name": "v1",
            "commit_sha": "a" * 40,
            "release_url": "https://github.com/owner/repository/releases/tag/v1",
            "source_snapshot": {},
            "source_snapshot_uri": "b2://draft/ingress/integration.json",
            "source_snapshot_sha256": "b" * 64,
            "published_at": "2026-07-23T10:15:30.123Z",
        },
    }


async def test_valid_round_trip_and_invalid_dead_letter() -> None:
    assert RABBITMQ_URL is not None
    manager = RabbitConnection(RabbitConnectionSettings(url=RABBITMQ_URL))
    connection = await manager.connect()
    channel = await connection.channel()
    topology = await declare_topology(
        channel,
        workflow_queue="oryn.events.workflow.integration",
        owner_dlq="oryn.dlq.platform.integration",
    )
    workflow_queue = topology.queues["oryn.events.workflow.integration"]
    dead_letter_queue = topology.queues["oryn.dlq.platform.integration"]
    await workflow_queue.purge()
    await dead_letter_queue.purge()

    handled: list[tuple[MessageEnvelope, StrictModel]] = []

    async def handler(envelope: MessageEnvelope, payload: StrictModel) -> None:
        handled.append((envelope, payload))

    try:
        publisher = AioPikaPublisher(manager)
        await publisher.publish(release_envelope())
        incoming = await workflow_queue.get(timeout=5, fail=True)
        await ValidatingConsumer(workflow_queue, handler).consume_one(incoming)
        assert [item[0].id for item in handled] == ["01J00000000000000000000000"]

        await topology.events.publish(
            aio_pika.Message(body=b'{"malformed":true}'),
            routing_key="oryn.release.detected.v1",
            mandatory=True,
        )
        invalid = await workflow_queue.get(timeout=5, fail=True)
        await ValidatingConsumer(workflow_queue, handler).consume_one(invalid)
        dead_letter = await dead_letter_queue.get(timeout=5, fail=True)
        assert dead_letter.body == b'{"malformed":true}'
        await dead_letter.ack()
    finally:
        await workflow_queue.delete(if_unused=False, if_empty=False)
        await dead_letter_queue.delete(if_unused=False, if_empty=False)
        await manager.close()
