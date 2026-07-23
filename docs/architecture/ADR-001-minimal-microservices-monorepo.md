# ADR-001: Minimal microservices in a monorepo

## Status

Accepted

## Context

Oryn is a three-week project for two to three builders, but the requested
architecture is microservices. The workloads also have real reasons to separate:
webhook/API latency, long-lived provider calls, CPU-heavy FFmpeg work, signing
key isolation, and storage/delivery permissions.

## Options considered

| Option | Benefits | Costs |
|---|---|---|
| Modular monolith | Fastest build and simplest operations | Does not satisfy the requested deployment model; poor workload/security isolation |
| Six small services in one monorepo | Independent deployment/scaling with shared developer workflow | Broker, contracts, tracing, and distributed failure complexity |
| Service per generation modality | Maximum scaling isolation | Too many codebases/deployments for the team and timeline |

## Decision

Use six deployable services: Edge, Workflow, Generation, Assembly, Provenance,
and Delivery. Keep them in one monorepo. Generation uses one codebase and image
with separate modality queues/worker profiles.

## Rationale

- Each boundary corresponds to a distinct workload or trust boundary.
- A monorepo keeps contracts, local setup, CI, and atomic cross-service changes
  manageable for a small team.
- Separate worker profiles preserve scaling without creating an image/audio/video
  service for every modality.

## Trade-offs

- The team accepts message contracts, eventual consistency, and more deployment
  units.
- The services share a PostgreSQL and RabbitMQ cluster during the MVP, so
  infrastructure failure domains are not fully isolated.

## Consequences

- Every service needs health checks, observability, idempotency, and ownership
  documentation.
- Shared packages are limited to contracts and platform plumbing; shared domain
  models are prohibited.
- A service may move to its own repository/database only after team or scaling
  evidence justifies it.

## Revisit trigger

- Team grows beyond ten engineers.
- A modality requires an independent release cadence or materially different
  runtime.
- Shared-cluster contention or permissions cannot meet production objectives.

