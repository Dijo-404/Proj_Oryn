# Plan 3 handoff

## Base integration SHA

`feda24e4ece8f76d862c34769bff248f52047dff` (`main`; the planned
`foundation/contracts-v1`/`integration` branch was not available in this checkout).

## Final feature SHA

Populate after the final commit.

## Actual layout

- `services/provenance`: RFC 8785 canonicalization, candidate construction,
  Ed25519 signing, verification, draft-storage fake, service-local schema SQL,
  and idempotent processor fake.
- `services/delivery`: immutable publication ordering, B2 raw-body webhook
  validation, notification interfaces/fake/Slack adapter, service-local schema SQL.
- `apps/dashboard`: strict Next App Router dashboard, frozen-contract-shaped
  generated-client placeholder, centralized API client, run list/detail/review UX.

## Database migrations and schema names

`oryn_provenance`: manifests, signing_keys (public metadata only),
verification_attempts, inbox_messages, outbox_events.

`oryn_delivery`: publications, b2_events, delivery_attempts, inbox_messages,
outbox_events.

Migration SQL files are `0001_initial.sql` under each service. The integration
owner must connect them to the repository's Alembic runner once the shared
platform package is merged.

## Start commands

```text
docker build services/provenance
docker build services/delivery
docker build apps/dashboard
```

The Plan 3 Compose fragment is `infra/compose/fragments/plan-3.yaml`; it must
be merged with the base fragment by the integration owner.

## Environment variables

See `infra/env/plan-3.env.example`. No values are committed. The private
Ed25519 key is read only by Provenance; Delivery does not load it.

## Events

Consumes: `oryn.provenance.prepare.requested.v1`,
`oryn.provenance.finalize.requested.v1`, `oryn.publication.requested.v1`, and
B2 `_events/` notifications. Produces the frozen provenance, publication, and
notification completion/failure event names listed in `plan/shared-contracts.md`.

## Canonicalization and signature format

Canonicalization uses the maintained `rfc8785` Python package, pinned to
`>=0.1.4,<1`; `canonicalize_json(value) -> bytes` is the only canonicalization
entry point. Duplicate JSON keys and non-finite numbers are rejected. The final
envelope records `rfc8785` and version `0.1.4`.

Signatures use Ed25519 from `cryptography`. `manifest.sig` is raw signature
bytes; `proof.signature` is the identical value encoded standard Base64. The
key fingerprint is SHA-256 of the raw 32-byte public key.

## B2 publication and marker behavior

The delivery processor validates every draft hash, writes/read-backs immutable
package objects with the requested retention, and writes `_events/<publication_id>.json`
only after all package objects pass. Existing keys are accepted only if their
entire hash/content/retention tuple matches. The production adapter writes
per-object governance/compliance retention and verifies the hash, size,
retention mode, and retain-until date after upload. Bucket creation, Object
Lock enablement, and least-privilege application keys remain operational
account gates. Marker notification rules have a read-only verifier and an
explicit, idempotent configurator that preserves unrelated rules; Backblaze
must enable the feature on the account first. See `docs/live-integrations.md`.

## Dashboard generated-client source

Plan 1 OpenAPI was not available. The checked-in placeholder derives exactly
from the frozen `RunView` and endpoint definitions in `plan/shared-contracts.md`.
Regenerate `apps/dashboard/src/lib/api/generated/client.ts` from Plan 1 OpenAPI
before integration; do not hand-edit it after that point.

## Commands and results

Delivery's six tests and Provenance's two tests passed as part of a repository-wide
run of 100 Python tests. Dashboard lint/typecheck passed, and the Delivery Docker
image built with the production B2/Object Lock and notification modules importable.

## Known limitations and integration steps

- The contract/platform foundation branch is absent, so RabbitMQ and SQLAlchemy
  adapters remain explicit integration boundaries rather than imports of a
  missing package.
- Production B2, PostgreSQL, RabbitMQ, and Slack calls require the shared stack
  and non-committed credentials; normal tests use fakes.
- Complete platform inbox/outbox relay binding, OpenAPI generation, dashboard
  Playwright flow, and the live B2/Slack runtime gate during integration.

## Contract proposals

None.
