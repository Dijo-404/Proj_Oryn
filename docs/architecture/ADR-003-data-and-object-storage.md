# ADR-003: PostgreSQL schema isolation and two B2 buckets

## Status

Accepted

## Context

Services need owned transactional metadata, while generated binaries are large.
Draft artifacts must expire, but approved artifacts must become immutable.
Applying both defaults to one bucket can lock rejected drafts or prevent
lifecycle deletion.

## Options considered

| Option | Benefits | Costs |
|---|---|---|
| Database server per service | Strong isolation | Too costly and operationally heavy for the hackathon |
| One database with shared tables | Fastest setup | Tight coupling and unclear ownership |
| One PostgreSQL cluster with schema/role isolation | Affordable and preserves boundaries | Shared infrastructure failure domain |
| One B2 bucket with prefixes | Fewer resources | Retention/lifecycle policy collision risk |
| Separate draft and published B2 buckets | Clear policy and permissions | Two buckets/keys to configure |

## Decision

Use one PostgreSQL cluster with one schema and role per service. Use one private
draft B2 bucket with lifecycle expiry and one private published B2 bucket with
Object Lock. Configure Event Notifications only for an `_events/` completion
marker prefix; Delivery writes a marker after the full package is verified.

## Rationale

- PostgreSQL provides the transactions needed for run state and outbox records.
- Schema/role isolation prevents accidental cross-service access while keeping
  the MVP affordable.
- Separate B2 buckets make draft deletion and published immutability
  independently safe and testable.

## Trade-offs

- PostgreSQL and RabbitMQ remain shared infrastructure failure domains.
- Published assets require presigned URLs or a delivery layer.
- B2 bucket setup and application keys are more involved.

## Consequences

- No cross-schema foreign keys or queries.
- Published object names are append-only and include publication IDs.
- A marker event means the whole publication is ready, not merely that one file
  in the package was uploaded.
- Object Lock is enabled only on the dedicated published bucket.
- Draft lifecycle settings never target published data.

## Revisit trigger

- A service needs independent backup/restore, residency, or scaling.
- Public delivery volume justifies a CDN/public distribution design.
