# Plan 1 — foundation, Edge Service, and Workflow Service

**Owner:** Team member 1

**Foundation branch:** `foundation/contracts-v1`

**Feature branch:** `feat/plan-1-control-plane`

**Base integration SHA:** `feda24e4ece8f76d862c34769bff248f52047dff`

**Implementation record (2026-07-24):** The repository had no integration or
foundation branch and the requested delivery target was one new branch.
Foundation and feature work were therefore bootstrapped together on
`feat/plan-1-control-plane`. The separate foundation PR, merge, and Plan 2/3
reviewer confirmations in F-06 remain integration-governance steps. Code,
validation evidence, and the immutable implementation SHA are recorded in
[`docs/handoffs/plan-1.md`](../docs/handoffs/plan-1.md).

**Estimated effort:** 12–15 focused developer-days

## 1. Outcome

Deliver the control plane that safely accepts GitHub releases, creates exactly
one run, drives the frozen state machine through RabbitMQ, exposes the dashboard
API, and records approval/rejection before requesting final signing and
publication.

This workstream also creates the shared contract and messaging foundation in a
short prerequisite PR. It does not implement media generation, FFmpeg,
provenance signing, B2 publication, Slack, or the dashboard.

## 2. Required reading

- [`README.md`](./README.md)
- [`shared-contracts.md`](./shared-contracts.md)
- [`merge-plan.md`](./merge-plan.md)
- [`docs/Oryn_Microservices_Base_Plan.md`](../docs/Oryn_Microservices_Base_Plan.md),
  especially sections 7.1, 7.2, 8, 9, 10, 11, 17–23
- [`ADR-001`](../docs/architecture/ADR-001-minimal-microservices-monorepo.md)
- [`ADR-002`](../docs/architecture/ADR-002-rabbitmq-outbox-inbox.md)

## 3. Exclusive path ownership

May edit:

```text
services/edge/**
services/workflow/**
packages/contracts/**                 # foundation only; frozen afterward
packages/platform_py/**
infra/compose/base/**
infra/compose/fragments/plan-1.yaml
infra/env/plan-1.env.example
docs/handoffs/plan-1.md
docs/handoffs/plan-1-contract-proposal-*.md
plan/plan-1.md
```

May edit on `foundation/contracts-v1` only:

```text
packages/contracts/**
packages/platform_py/**
infra/compose/base/**
```

Must not edit:

```text
services/generation/**
services/assembly/**
services/provenance/**
services/delivery/**
apps/dashboard/**
compose.yaml
.env.example
Makefile
README.md
.github/**
tests/e2e/**
infra/railway/**
plan/shared-contracts.md
plan/README.md
plan/merge-plan.md
```

## 4. External interfaces

### Consumes

```text
GitHub release webhook with action=published
oryn.generation.*.completed.v1
oryn.generation.*.failed.v1
oryn.assembly.completed.v1
oryn.assembly.failed.v1
oryn.provenance.prepared.v1
oryn.provenance.prepare.failed.v1
oryn.provenance.finalized.v1
oryn.provenance.finalize.failed.v1
oryn.publication.completed.v1
oryn.publication.failed.v1
oryn.notification.completed.v1
```

### Produces

```text
oryn.release.detected.v1
oryn.generation.script.requested.v1
oryn.generation.image.requested.v1
oryn.generation.voice.requested.v1
oryn.generation.score.requested.v1
oryn.generation.video.requested.v1       # only when policy enables stretch
oryn.assembly.requested.v1
oryn.provenance.prepare.requested.v1
oryn.run.approved.v1
oryn.run.rejected.v1
oryn.provenance.finalize.requested.v1
oryn.publication.requested.v1
```

All payloads MUST match [`shared-contracts.md`](./shared-contracts.md).

## 5. Required implementation layout

```text
packages/
├── contracts/
│   ├── pyproject.toml
│   ├── schemas/
│   │   ├── envelope.v1.schema.json
│   │   ├── artifact-ref.v1.schema.json
│   │   ├── failure-data.v1.schema.json
│   │   ├── release.detected.v1.schema.json
│   │   ├── generation.requested.v1.schema.json
│   │   ├── generation.completed.v1.schema.json
│   │   ├── generation.failed.v1.schema.json
│   │   ├── assembly.requested.v1.schema.json
│   │   ├── assembly.completed.v1.schema.json
│   │   ├── assembly.failed.v1.schema.json
│   │   ├── provenance.prepare.requested.v1.schema.json
│   │   ├── provenance.prepared.v1.schema.json
│   │   ├── provenance.prepare.failed.v1.schema.json
│   │   ├── run.decision.v1.schema.json
│   │   ├── provenance.finalize.requested.v1.schema.json
│   │   ├── provenance.finalized.v1.schema.json
│   │   ├── provenance.finalize.failed.v1.schema.json
│   │   ├── publication.requested.v1.schema.json
│   │   ├── publication.completed.v1.schema.json
│   │   ├── publication.failed.v1.schema.json
│   │   └── notification.completed.v1.schema.json
│   ├── src/oryn_contracts/
│   │   ├── envelope.py
│   │   ├── events.py
│   │   ├── values.py
│   │   ├── states.py
│   │   └── validation.py
│   └── tests/
├── platform_py/
│   ├── pyproject.toml
│   ├── src/oryn_platform/
│   │   ├── messaging/
│   │   │   ├── connection.py
│   │   │   ├── publisher.py
│   │   │   ├── consumer.py
│   │   │   ├── retry.py
│   │   │   └── topology.py
│   │   ├── outbox/
│   │   │   ├── models.py
│   │   │   └── relay.py
│   │   ├── inbox/
│   │   │   └── guard.py
│   │   ├── observability/
│   │   │   ├── logging.py
│   │   │   └── tracing.py
│   │   └── health.py
│   └── tests/
services/
├── edge/
│   ├── pyproject.toml
│   ├── Dockerfile
│   ├── alembic.ini
│   ├── migrations/
│   ├── src/oryn_edge/
│   │   ├── main.py
│   │   ├── config.py
│   │   ├── api/
│   │   │   ├── auth.py
│   │   │   ├── projects.py
│   │   │   ├── runs.py
│   │   │   └── webhooks_github.py
│   │   ├── github/
│   │   │   ├── signatures.py
│   │   │   ├── client.py
│   │   │   ├── tags.py
│   │   │   └── normalization.py
│   │   ├── auth/
│   │   ├── persistence/
│   │   └── services/
│   └── tests/
└── workflow/
    ├── pyproject.toml
    ├── Dockerfile
    ├── alembic.ini
    ├── migrations/
    ├── src/oryn_workflow/
    │   ├── main.py
    │   ├── config.py
    │   ├── api/internal.py
    │   ├── domain/
    │   │   ├── states.py
    │   │   ├── transitions.py
    │   │   ├── policies.py
    │   │   └── costs.py
    │   ├── consumers/
    │   ├── commands/
    │   ├── persistence/
    │   └── projections/
    └── tests/
```

Equivalent filenames are acceptable only when responsibilities remain clear and
the handoff maps the actual layout.

## 6. Foundation checkpoint

Complete these tasks on `foundation/contracts-v1`. Do not add Edge or Workflow
business behavior on this branch.

### F-01 — create Python workspace packages

- [ ] Create `oryn-contracts` and `oryn-platform` installable packages.
- [ ] Configure Python 3.12, Ruff, mypy, Pytest, and package build metadata.
- [ ] Keep dependencies minimal and pinned.
- [ ] Ensure Plan 2 and Plan 3 services can install both packages from the
      monorepo without importing either service.

Acceptance:

```text
Both packages build.
An isolated Python process imports oryn_contracts and oryn_platform.
No service package is a dependency of either shared package.
```

### F-02 — implement frozen contract schemas and models

- [ ] Implement every file listed under `packages/contracts/schemas/`.
- [ ] Implement strict Pydantic v2 models mirroring the schemas.
- [ ] Implement event type constants; no free-form event names in services.
- [ ] Implement the exact RunState enum and legal transitions.
- [ ] Validate hash, timestamp, URI, money, and ID formats.
- [ ] Add example fixtures from `shared-contracts.md`.

Acceptance:

```text
Every documented valid example passes JSON Schema and Pydantic validation.
Missing required fields fail.
Unknown fields fail.
Invalid hashes, negative costs, and non-B2 artifact URIs fail.
Schema and Pydantic serialized JSON are equivalent.
```

### F-03 — implement messaging primitives

- [ ] RabbitMQ connection with reconnect and bounded startup retry.
- [ ] Topology declaration exactly matching `shared-contracts.md`.
- [ ] Publisher confirms.
- [ ] Manual-ack consumer wrapper.
- [ ] Pydantic/schema validation before handler invocation.
- [ ] Trace/correlation propagation.
- [ ] DLQ routing for invalid or exhausted messages.
- [ ] Delayed retry abstraction with jitter; no hot requeue.

The wrapper MUST allow handlers to control transaction scope and acknowledge
only after commit.

Acceptance:

```text
Publish/consume round-trip preserves the envelope.
An invalid bound message goes to the correct DLQ.
A handler exception does not acknowledge the message.
Publisher confirm failure is observable and retryable.
```

### F-04 — implement reusable inbox/outbox

- [ ] Define SQLAlchemy mixins/helpers, not shared service tables.
- [ ] Outbox row includes event ID/type/payload, state, attempts, timestamps.
- [ ] Inbox row has unique message ID and processed timestamp.
- [ ] Relay uses row locking/skip-locked semantics so two relays do not
      double-publish a row concurrently.
- [ ] Publisher confirmation marks the row published.
- [ ] Consumer helper distinguishes first delivery from an already committed
      duplicate.

Each service owns and migrates its own physical inbox/outbox tables.

Acceptance:

```text
State and outbox insert can share one service transaction.
Duplicate message IDs produce one domain effect.
Relay restart resumes unpublished rows.
Two relays do not corrupt outbox state.
```

### F-05 — base local infrastructure

- [ ] Add PostgreSQL and RabbitMQ definitions under `infra/compose/base/`.
- [ ] Add health checks and named development volumes.
- [ ] Add RabbitMQ definitions/config only if required for DLX/topology.
- [ ] Do not add application services to a root Compose file.

### F-06 — foundation review gate

- [ ] Run all contract/platform tests against real PostgreSQL and RabbitMQ.
- [ ] Record commands/results in `docs/handoffs/plan-1.md` under
      `Foundation checkpoint`.
- [ ] Open the foundation PR.
- [ ] Plan 2 and Plan 3 reviewers confirm they can consume the packages.
- [ ] Merge into `integration`.
- [ ] Record the merge SHA.
- [ ] Create all three feature branches from that SHA.

The contract becomes read-only after this step.

## 7. Feature implementation tasks

Complete these tasks on `feat/plan-1-control-plane`, created after F-06.

### P1-01 — Edge and Workflow service skeletons

- [ ] Create independent packages, Dockerfiles, configuration, health routes,
      migrations, and tests.
- [ ] Use separate database URLs/roles and schema search paths:
      `oryn_edge` and `oryn_workflow`.
- [ ] Add structured logging fields defined in the base plan.
- [ ] Add readiness checks for required dependencies.
- [ ] Do not create cross-schema models or queries.

### P1-02 — Edge persistence

Implement:

```text
projects
github_installations
webhook_deliveries
users
sessions
outbox_events
```

Requirements:

- [ ] `webhook_deliveries.delivery_id` is unique/primary.
- [ ] Store payload hash and normalized metadata; raw body goes to the private
      source snapshot, not application logs.
- [ ] Session tokens are random and stored as hashes.
- [ ] Project uniqueness covers GitHub repository ID.
- [ ] Migrations are forward-only and service-local.

### P1-03 — GitHub webhook ingress

Implement `POST /webhooks/github`:

1. Read and preserve raw bytes.
2. Require `X-Hub-Signature-256`, `X-GitHub-Delivery`, and
   `X-GitHub-Event`.
3. Compute HMAC-SHA256 and compare in constant time before JSON parsing.
4. Require event `release` and allow only configured actions, initially
   `published`.
5. Insert/detect delivery ID idempotently.
6. Normalize the release.
7. Resolve `refs/tags/<tag>`; dereference annotated tag objects until a commit.
8. Create the normalized source snapshot and its SHA-256.
9. Persist delivery and outbox event in one transaction.
10. Return `202` after commit, without waiting for RabbitMQ or Workflow.

Behavior:

- Duplicate delivery with the same payload hash returns `202` and emits no new
  event.
- Duplicate delivery with a different payload hash returns `409` and raises an
  operator alert.
- Invalid signature returns `401` or `403`; it never creates a delivery row.
- Unsupported event/action returns `202` with no run event so GitHub does not
  retry a valid but irrelevant webhook.
- GitHub API failure before commit returns a retryable `503`.

### P1-04 — GitHub authentication and projects

- [ ] Implement GitHub OAuth login/callback/logout.
- [ ] Use HTTP-only, Secure, SameSite=Lax cookies.
- [ ] Add OAuth state and CSRF protection.
- [ ] Enforce the reviewer allowlist from configuration.
- [ ] Implement `GET/POST /v1/projects`.
- [ ] Store GitHub App installation identifiers, never installation tokens.
- [ ] Request only Contents read and Release event permissions.

For local tests, provide a deterministic fake OAuth/session fixture.

### P1-05 — Workflow persistence and state engine

Implement:

```text
runs
run_steps
approvals
run_failures
inbox_messages
outbox_events
idempotency_records
```

Requirements:

- [ ] `runs.state_version` increments on every state change.
- [ ] State transitions are a pure tested function using the frozen enum.
- [ ] Apply row lock or optimistic compare-and-swap for commands.
- [ ] Approval idempotency key and publication ID are unique per run.
- [ ] A terminal run never transitions again.
- [ ] Store only artifact references and safe failure details.

### P1-06 — release creation and script dispatch

On `oryn.release.detected.v1`:

- [ ] Deduplicate with inbox.
- [ ] Enforce one run per `(project_id, github_release_id, commit_sha)`.
- [ ] Create run in `RECEIVED`.
- [ ] Create the script step and stable idempotency key.
- [ ] Reserve estimated script cost.
- [ ] In one transaction, move to `SCRIPTING` and write
      `oryn.generation.script.requested.v1` to outbox.
- [ ] A duplicate release event returns the existing run without another
      command.

### P1-07 — generation fan-out/fan-in

On script completion:

- [ ] Validate run/step/input hash and current state.
- [ ] Store storyboard and Genblaze manifest references.
- [ ] Move to `GENERATING`.
- [ ] Create required image and voice steps.
- [ ] Create score only when enabled and budget permits.
- [ ] Create stretch video only when explicitly enabled; default disabled.
- [ ] Emit all selected commands in the same transaction.

Fan-in:

- [ ] Accept results in any order.
- [ ] Ignore committed duplicates.
- [ ] Do not assemble until all required modalities succeed.
- [ ] Treat optional score failure as skipped only when policy permits.
- [ ] If a required modality fails after Generation exhausts its policy, record
      `failed_stage` and move to `FAILED`.
- [ ] Sum integer `actual_cost_microusd`.
- [ ] Stop before dispatch when remaining budget is insufficient.

### P1-08 — assembly and provenance preparation

- [ ] When required generation steps complete, compute `input_set_hash`.
- [ ] Move to `ASSEMBLING` and emit one idempotent assembly command.
- [ ] On valid assembly completion, store release video reference.
- [ ] Move to `PROVENANCE_PREPARING` and emit one prepare command containing the
      exact source, artifacts, and Genblaze manifest references.
- [ ] On `oryn.provenance.prepared.v1`, store the candidate artifact/hash and
      move to `AWAITING_APPROVAL`.
- [ ] Reject hash/run/step mismatches as invalid messages.

### P1-09 — approval and rejection

Implement approval:

- [ ] Authenticated allowlisted reviewer only.
- [ ] Require `Idempotency-Key`, current `state_version`, and the candidate hash
      displayed by the dashboard.
- [ ] Allow only in `AWAITING_APPROVAL`.
- [ ] In one transaction, insert approval, increment state version, move to
      `PROVENANCE_SIGNING`, emit `oryn.run.approved.v1`, and emit
      `oryn.provenance.finalize.requested.v1`.
- [ ] Same idempotency key and body returns the original result.
- [ ] Same key with a different body returns `409`.
- [ ] Stale version or candidate hash returns `409`.

Implement rejection:

- [ ] Same concurrency/idempotency rules.
- [ ] Require a 1–1000 character reason.
- [ ] Move to terminal `REJECTED`.
- [ ] Emit `oryn.run.rejected.v1`.
- [ ] Never emit finalize or publication commands.

### P1-10 — finalization and publication orchestration

- [ ] On `oryn.provenance.finalized.v1`, validate candidate relationship,
      signature metadata, and artifact references.
- [ ] Allocate a stable publication ID/idempotency key.
- [ ] Move to `PUBLISHING` and emit `oryn.publication.requested.v1`.
- [ ] On publication completion, validate run/publication IDs and retention
      verification, then move to terminal `PUBLISHED`.
- [ ] Publication failure moves to `FAILED` with `failed_stage=PUBLISHING`.
- [ ] Notification completion updates projection/audit only; it does not change
      a published run back to a processing state.

### P1-11 — retry and cancellation

- [ ] Retry allowed only from `FAILED`.
- [ ] Use stored `failed_stage`; do not accept arbitrary state jumps.
- [ ] Generate a new step attempt while retaining audit history.
- [ ] Preserve logical idempotency rules so an already completed external effect
      is reconciled, not duplicated.
- [ ] Cancellation allowed only in states listed in `shared-contracts.md`.
- [ ] Cancellation stops new dispatch; already running providers may complete
      but their late results do not advance the run.

### P1-12 — public run API and OpenAPI

Implement all frozen endpoints and `RunView`.

- [ ] Cursor pagination with bounded `limit` default 20, max 100.
- [ ] Filter by project, exact state, tag, and date.
- [ ] Return safe provider/failure data only.
- [ ] Artifact endpoint returns references, not B2 credentials.
- [ ] Download URL endpoint delegates to a narrow storage adapter and returns a
      short-lived GET URL.
- [ ] Verify endpoint emits/requests a verification operation without blocking
      on large downloads.
- [ ] Expose a stable OpenAPI document for Plan 3 client generation.
- [ ] Use the frozen problem-details error shape.

If live B2 presigning is not available on this workstream, implement an adapter
protocol and fake. Plan 3 supplies the integrated implementation through the
public interface during wiring; do not import Delivery code.

### P1-13 — reconciliation and operational safety

- [ ] Outbox relay runs independently of HTTP processes.
- [ ] Add a reconciliation job for stuck outbox rows and runs whose expected
      result event was lost.
- [ ] Add queue/run/provider cost metrics.
- [ ] Add structured audit log for state transitions and reviewer decisions.
- [ ] Never log release bodies, prompts, tokens, webhook secrets, or cookies.

### P1-14 — integration fragments and handoff

Create:

```text
infra/compose/fragments/plan-1.yaml
infra/env/plan-1.env.example
docs/handoffs/plan-1.md
```

The Compose fragment defines Edge HTTP, Workflow consumer/API, and outbox relay
processes. It references but does not redefine the shared PostgreSQL/RabbitMQ
base.

The environment fragment lists names and safe descriptions only:

```text
EDGE_DATABASE_URL
WORKFLOW_DATABASE_URL
ORYN_RABBITMQ_URL
GITHUB_APP_ID
GITHUB_APP_PRIVATE_KEY
GITHUB_WEBHOOK_SECRET
GITHUB_OAUTH_CLIENT_ID
GITHUB_OAUTH_CLIENT_SECRET
ORYN_SESSION_SECRET
ORYN_REVIEWER_ALLOWLIST
ORYN_RELEASE_POLICY_PATH
B2_KEY_ID
B2_APP_KEY
B2_REGION
B2_DRAFT_BUCKET
```

## 8. Test plan

### Unit

- [ ] Official GitHub HMAC test vector passes.
- [ ] Missing/invalid signature fails before parsing.
- [ ] Annotated and lightweight tags resolve to the same commit form.
- [ ] Release normalization has stable hash ordering.
- [ ] Every legal state transition passes; every illegal transition fails.
- [ ] Budget arithmetic uses integer microdollars.
- [ ] Approval/rejection concurrency rules.
- [ ] Idempotency same-key/same-body and same-key/different-body behavior.

### Integration with PostgreSQL/RabbitMQ

- [ ] Webhook commit creates one outbox row.
- [ ] Duplicate GitHub delivery creates no second event.
- [ ] Duplicate RabbitMQ message creates one domain effect.
- [ ] Crash after domain commit but before ack is safe.
- [ ] Crash after outbox insert but before publish resumes.
- [ ] Results arriving voice → image → score and score → image → voice produce
      the same assembly command.
- [ ] Failed required generation never dispatches assembly.
- [ ] Approval emits finalize but not publication.
- [ ] Finalized manifest emits exactly one publication.
- [ ] Publication completion produces `PUBLISHED`.

### API

- [ ] Unauthenticated reviewer endpoints return `401`.
- [ ] Non-allowlisted user returns `403`.
- [ ] Stale approval returns `409`.
- [ ] Invalid request returns frozen `422` problem response.
- [ ] OpenAPI validates and the Plan 3 TypeScript generator can consume it.

### Contract

- [ ] All produced messages validate against frozen schemas.
- [ ] All consumed fixtures validate before handler execution.
- [ ] Branch changes no files owned by Plans 2 or 3.

## 9. P0 completion gate

- [ ] F-01 through F-06 merged before feature work begins.
- [ ] P1-01 through P1-14 complete.
- [ ] Edge and Workflow images build.
- [ ] Tests pass without GitHub/B2/provider credentials.
- [ ] Fake result events can drive a release from webhook to
      `AWAITING_APPROVAL`, through approval/finalization, and to `PUBLISHED`.
- [ ] No publication request exists without an approval record.
- [ ] Handoff and integration fragments are complete.

## 10. Handoff format

`docs/handoffs/plan-1.md` MUST contain:

```text
Base integration SHA
Final feature SHA
Actual file layout
Database migrations and schema names
Processes/start commands
Environment variables
Events consumed and produced
OpenAPI artifact path and digest
Commands run
Test counts/results
Known limitations
Contract proposals, if any
Integration steps required
```
