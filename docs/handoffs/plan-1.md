# Plan 1 handoff

## Revisions

- Base integration SHA: `feda24e4ece8f76d862c34769bff248f52047dff`
- Final feature implementation SHA:
  `64237f3b6081accefbf6f6da749e92f4d72a35eb`
- Branch: `feat/plan-1-control-plane`
- OpenAPI artifact: `services/edge/openapi.json`
- OpenAPI SHA-256:
  `580d31ff3a669227aa417176daaf186c4092bf190ba6545f711a89c460c27059`

There was no literal `phase-1.md` or pre-existing integration/foundation branch
in the repository. This implementation follows `plan/plan-1.md` and keeps the
foundation and feature changes on the one new branch requested for this
bootstrap.

## Actual file layout

```text
packages/contracts/
  schemas/                         21 deterministic JSON Schemas
  src/oryn_contracts/              envelope, events, HTTP, states, validation
  tests/
packages/platform_py/
  src/oryn_platform/
    inbox/ outbox/ messaging/ observability/
  tests/                           unit plus live PostgreSQL/RabbitMQ checks
services/edge/
  migrations/
  src/oryn_edge/
    api/ auth/ github/ persistence/ services/
  tests/
  openapi.json
services/workflow/
  migrations/
  src/oryn_workflow/
    api/ domain/ persistence/ projections/ services/
  tests/
infra/
  compose/base/
  compose/fragments/plan-1.yaml
  env/plan-1.env.example
```

The service responsibilities match the planned layout; Workflow orchestration
is consolidated in `services/workflow/src/oryn_workflow/services/engine.py`.

## Database migrations and schemas

- `services/edge/migrations/versions/0001_edge_initial.py` owns schema
  `oryn_edge` and tables `projects`, `github_installations`,
  `webhook_deliveries`, `users`, `sessions`, and `outbox_events`.
- `services/workflow/migrations/versions/0001_workflow_initial.py` owns schema
  `oryn_workflow` and tables `runs`, `run_steps`, `approvals`,
  `run_failures`, `inbox_messages`, `outbox_events`, and
  `idempotency_records`.
- Each schema has its own `alembic_version` table.
- `infra/compose/base/postgres/init/001-plan-1-roles.sql` provisions the two
  roles and schemas. Service migrations create only service-local tables.
- Live validation found 15 total tables, no cross-schema foreign keys, and no
  service-role access to the other service's schema.

Run migrations:

```text
cd services/edge && uv run alembic upgrade head
cd services/workflow && uv run alembic upgrade head
```

## Processes and start commands

```text
python -m oryn_edge.main api
python -m oryn_edge.main relay

python -m oryn_workflow.main api
python -m oryn_workflow.main consumer
python -m oryn_workflow.main relay
python -m oryn_workflow.main reconcile
```

Local stack:

```text
docker compose --project-directory . \
  -f infra/compose/base/compose.yaml \
  -f infra/compose/fragments/plan-1.yaml up -d --build
```

The Compose fragment runs Edge API/migration/relay and Workflow
API/migration/consumer/relay as separate processes using shared service images.

## Environment variables

The safe template is `infra/env/plan-1.env.example`. It documents:

```text
EDGE_DATABASE_URL
WORKFLOW_DATABASE_URL
ORYN_RABBITMQ_URL
ORYN_POSTGRES_HOST_PORT
ORYN_RABBITMQ_HOST_PORT
ORYN_RABBITMQ_MANAGEMENT_HOST_PORT
ORYN_WORKFLOW_BASE_URL
GITHUB_APP_ID
GITHUB_APP_PRIVATE_KEY
GITHUB_WEBHOOK_SECRET
GITHUB_OAUTH_CLIENT_ID
GITHUB_OAUTH_CLIENT_SECRET
GITHUB_OAUTH_REDIRECT_URI
ORYN_SESSION_SECRET
ORYN_REVIEWER_ALLOWLIST
ORYN_RELEASE_POLICY_PATH
ORYN_POLICY_VERSION
ORYN_MAX_COST_MICROUSD
B2_KEY_ID
B2_APP_KEY
B2_REGION
B2_DRAFT_BUCKET
```

All values are blank or local-only defaults; no production credential is
committed.

## Events

Workflow consumes:

```text
oryn.release.detected.v1
oryn.generation.{script,image,voice,score,video}.{completed,failed}.v1
oryn.assembly.{completed,failed}.v1
oryn.provenance.prepared.v1
oryn.provenance.prepare.failed.v1
oryn.provenance.finalized.v1
oryn.provenance.finalize.failed.v1
oryn.publication.{completed,failed}.v1
oryn.notification.completed.v1
```

Edge/Workflow produce:

```text
oryn.release.detected.v1
oryn.generation.{script,image,voice,score,video}.requested.v1
oryn.assembly.requested.v1
oryn.provenance.prepare.requested.v1
oryn.run.{approved,rejected}.v1
oryn.provenance.finalize.requested.v1
oryn.publication.requested.v1
```

All publishers validate the strict envelope and event payload before sending.
The frozen topology uses publisher confirms, manual acknowledgement, durable
queues, owner DLQs, bounded startup retry, and deterministic retry delay.

## Commands run and results

Each of the four Python projects passed:

```text
uv lock --check
uv run ruff format --check .
uv run ruff check .
uv run pytest -q
uv run mypy
uv build
```

Results:

- Contracts: 19 passed.
- Platform: 7 passed, including live PostgreSQL and RabbitMQ integration.
- Edge: 10 passed.
- Workflow: 5 passed, including the deterministic release-to-published
  walking skeleton and duplicate suppression.
- Total: 41 passed; Ruff and strict mypy clean; four sdists and wheels built.
- Schema export repeated with the same aggregate digest and 21 files.
- OpenAPI export repeated with the same digest shown above.
- Both Alembic migrations applied with isolated service roles.
- Both Docker images built.
- The full Compose stack started healthy, including migration, API, consumer,
  and relay processes.
- A live broker/database probe delivered `oryn.release.detected.v1`, persisted
  one `SCRIPTING` run at state version 1, and emitted one validated
  `oryn.generation.script.requested.v1` command. Probe rows were removed.
- Ownership and embedded-secret scans were clean.

## Known limitations

- F-06's separate foundation PR/merge and Plan 2/3 reviewer confirmations
  require repository coordination and were not fabricated on this single
  bootstrap branch.
- Live GitHub OAuth/App calls and live B2 calls require credentials and were not
  exercised. GitHub behavior is covered with deterministic clients and the
  official webhook HMAC vector.
- Source snapshots and artifact download URLs use narrow development adapters.
  Plan 3 must supply the B2-backed implementations through those interfaces.
- The verification and public-key endpoints preserve the frozen HTTP surface;
  Plan 3 must connect them to Provenance verification/key operations.
- Provider, FFmpeg, signing, publication, notification, dashboard, and complete
  cross-plan E2E behavior remain owned by Plans 2 and 3.

## Contract proposals

None. No frozen event name, payload, state, transition, routing key, or HTTP
endpoint was changed.

## Integration steps required

1. Review the shared packages at the feature implementation SHA and obtain the
   Plan 2/3 consumption confirmations required by F-06.
2. Merge this branch into the chosen integration branch, then rebase Plan 2 and
   Plan 3 work on that integration SHA.
3. Have the integration owner combine all Compose fragments; this branch does
   not edit the protected root Compose file.
4. Generate the Plan 3 client from `services/edge/openapi.json` and wire the
   storage, verification, and public-key adapters without importing another
   service package.
5. Provision production PostgreSQL roles, RabbitMQ TLS/users/vhost, GitHub
   credentials, private draft B2 storage, and hosted secrets before deployment.
6. Apply both service migrations before starting APIs, consumers, or relays.
