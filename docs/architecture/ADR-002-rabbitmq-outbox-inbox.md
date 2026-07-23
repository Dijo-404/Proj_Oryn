# ADR-002: RabbitMQ with transactional outbox and inbox

## Status

Accepted

## Context

GitHub and B2 webhooks must acknowledge quickly, while generation and assembly
can take minutes. Broker delivery is at least once, and losing or duplicating a
command can waste money or publish twice.

## Options considered

| Option | Benefits | Costs |
|---|---|---|
| Synchronous REST chain | Simple request flow | Timeouts, cascading failures, no durable async work |
| Redis task queue | Fast setup | Weaker routing/audit semantics for this event-heavy design |
| RabbitMQ + direct consumers | Durable queues, routing, DLQ, publisher confirms | Requires idempotency and event-contract discipline |
| Kafka | Strong event log and replay | Excessive operational and conceptual cost for MVP volume |

## Decision

Use RabbitMQ for commands and integration events. Use a PostgreSQL
transactional outbox for producers and a unique-message inbox for consumers.
Use explicit JSON contracts and `aio-pika`.

## Rationale

- RabbitMQ fits heterogeneous jobs and targeted modality queues.
- Publisher confirms, manual acknowledgements, prefetch, TTL retries, and
  dead-letter queues cover the needed failure modes.
- Outbox/inbox closes the practical gaps between database commits and broker
  acknowledgement without distributed transactions.

## Trade-offs

- End-to-end effects are not exactly once; they are at least once with
  idempotent processing.
- The team must build and test outbox relay, duplicate suppression, and
  reconciliation.

## Consequences

- Consumers never assume ordering across queues.
- Commands carry stable idempotency keys.
- Events use versioned schemas.
- Media is stored in B2 and messages contain only metadata/object references.

## Revisit trigger

- Sustained event volume or replay/analytics requirements justify an event log.
- A managed workflow engine materially simplifies long-running orchestration.

