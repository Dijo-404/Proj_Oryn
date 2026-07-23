# ADR-006: Docker Compose locally and Railway for the demo

## Status

Accepted

## Context

The application contains multiple HTTP and worker services plus PostgreSQL and
RabbitMQ. The team needs reproducible local development and a public dashboard
without spending the hackathon operating Kubernetes.

## Options considered

| Option | Benefits | Costs |
|---|---|---|
| Docker Compose on one VM | Simple mental model | Manual deployment, TLS, recovery, and public routing |
| Kubernetes | Strong scheduling and scaling | Excessive setup/operations for three weeks |
| Railway services from a monorepo | Quick public/private service deployment | Platform cost/limits and some vendor-specific configuration |
| Serverless functions | Scale-to-zero | Poor fit for FFmpeg and long-lived worker consumers |

## Decision

Use Docker Compose for local dependencies and service orchestration. Deploy one
Railway service per Dockerfile/worker profile for the demo, with PostgreSQL and
RabbitMQ reachable through private networking.

## Rationale

- Every component remains an ordinary OCI container.
- Railway supports monorepo services and maps Compose concepts to individual
  hosted services.
- The plan avoids Kubernetes while preserving independent deployments.

## Trade-offs

- Hosted service count can cost more than a monolith.
- RabbitMQ and PostgreSQL operations/backups still need attention.
- Assembly resource limits must be measured early.

## Consequences

- Railway configuration is isolated under `infra/railway`.
- Service code does not use Railway-specific APIs.
- Assembly can move to another container host without changing contracts.

## Revisit trigger

- Assembly cannot meet CPU/disk/runtime needs.
- Production SLOs require autoscaling, multi-region, or stronger managed
  database/broker guarantees.

