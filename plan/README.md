# Oryn parallel implementation plans

This directory turns the architecture in
[`docs/Oryn_Microservices_Base_Plan.md`](../docs/Oryn_Microservices_Base_Plan.md)
into three independently executable work packages.

The plans are written for either human developers or coding agents. Normative
words such as **MUST**, **MUST NOT**, **SHALL**, and **SHOULD** are intentional.

## Files

| File | Owner | Scope |
|---|---|---|
| [`shared-contracts.md`](./shared-contracts.md) | Integration owner | Frozen states, messages, HTTP views, identifiers, and compatibility rules |
| [`plan-1.md`](./plan-1.md) | Team member 1 | Foundation, Edge Service, Workflow Service |
| [`plan-2.md`](./plan-2.md) | Team member 2 | Generation Service, Assembly Service |
| [`plan-3.md`](./plan-3.md) | Team member 3 | Provenance Service, Delivery Service, dashboard |
| [`merge-plan.md`](./merge-plan.md) | Integration owner | Branch creation, PR gates, merge order, wiring, and final verification |

## Required reading order

Every implementer MUST read these files before changing code:

1. [`docs/Oryn_Microservices_Base_Plan.md`](../docs/Oryn_Microservices_Base_Plan.md)
2. The ADRs relevant to the assigned services under
   [`docs/architecture/`](../docs/architecture/)
3. This file.
4. [`shared-contracts.md`](./shared-contracts.md)
5. The assigned `plan-N.md`.
6. [`merge-plan.md`](./merge-plan.md)

If a work-package instruction conflicts with the base architecture, the
work-package instruction wins only for path ownership and implementation
sequencing. Architectural behavior and security rules still come from the base
plan and ADRs. A genuine behavioral conflict requires a contract/ADR proposal;
the implementer MUST NOT silently choose one interpretation.

## Branch model

All feature work starts from the same `integration` commit after the contract
foundation is merged.

```text
main
└── integration
    ├── feat/plan-1-control-plane
    ├── feat/plan-2-media-pipeline
    └── feat/plan-3-trust-delivery-ui
```

There is one short prerequisite branch:

```text
foundation/contracts-v1
```

Team member 1 completes only the `F-*` tasks in `plan-1.md` on that branch. The
team reviews and merges it into `integration`. All three feature branches are
then created from the resulting integration commit. This foundation checkpoint
MUST take hours, not days; it creates contracts and service plumbing, not
business features.

## Workstream ownership

An owner may create, edit, move, or delete files only inside the paths assigned
to that workstream. Reading any path is allowed.

| Path | Owner |
|---|---|
| `services/edge/**` | Plan 1 |
| `services/workflow/**` | Plan 1 |
| `packages/contracts/**` | Plan 1 during foundation; frozen afterward |
| `packages/platform_py/**` | Plan 1 |
| `infra/compose/base/**` | Plan 1 |
| `infra/compose/fragments/plan-1.yaml` | Plan 1 |
| `infra/env/plan-1.env.example` | Plan 1 |
| `docs/handoffs/plan-1.md` | Plan 1 |
| `plan/plan-1.md` | Plan 1 may mark its checkboxes |
| `services/generation/**` | Plan 2 |
| `services/assembly/**` | Plan 2 |
| `tests/fixtures/media/**` | Plan 2 |
| `infra/compose/fragments/plan-2.yaml` | Plan 2 |
| `infra/env/plan-2.env.example` | Plan 2 |
| `docs/handoffs/plan-2.md` | Plan 2 |
| `plan/plan-2.md` | Plan 2 may mark its checkboxes |
| `services/provenance/**` | Plan 3 |
| `services/delivery/**` | Plan 3 |
| `apps/dashboard/**` | Plan 3 |
| `tests/fixtures/provenance/**` | Plan 3 |
| `infra/compose/fragments/plan-3.yaml` | Plan 3 |
| `infra/env/plan-3.env.example` | Plan 3 |
| `docs/handoffs/plan-3.md` | Plan 3 |
| `plan/plan-3.md` | Plan 3 may mark its checkboxes |
| Root files, `.github/**`, `tests/e2e/**`, `infra/railway/**` | Integration owner on `integration/wiring` only |
| All other `docs/**` and `plan/**` files | Integration owner |

The feature branches MUST NOT edit `compose.yaml`, root `.env.example`, root
`Makefile`, root `README.md`, `.github/**`, `tests/e2e/**`, or
`infra/railway/**`. Each workstream provides a uniquely named integration
fragment instead.

## Contract freeze

After `foundation/contracts-v1` is merged:

- `packages/contracts/**` is read-only to all three feature branches.
- Event type names, payload fields, state names, HTTP fields, and schema
  versions in [`shared-contracts.md`](./shared-contracts.md) are frozen.
- Consumers MUST accept the frozen schema exactly.
- Producers MUST emit the frozen schema exactly.
- No branch may add an unreviewed required field.

If implementation exposes a missing or unsafe contract:

1. Do not edit the shared schema on the feature branch.
2. Add a uniquely named proposal:
   `docs/handoffs/plan-N-contract-proposal-<short-name>.md`.
3. Describe the current contract, requested change, producer, consumers,
   migration order, and why an optional field cannot solve it.
4. Continue with an adapter or test double where safe.
5. The integration owner decides in a dedicated contract PR.

## Rules for implementation agents

An agent executing a plan MUST:

- Work only on the assigned branch and owned paths.
- Inspect the current repository before creating files.
- Preserve unrelated user changes.
- Implement tasks in dependency order.
- Use the frozen contract package rather than copying schemas into a service.
- Keep service-specific migrations inside that service.
- Add tests with each behavior, not at the end.
- Use fake providers/storage/delivery in normal tests; live APIs are manual.
- Never commit credentials, provider responses containing secrets, generated
  media larger than small fixtures, or private signing keys.
- Never execute release-note content as code or shell input.
- Record commands and results in the owned handoff file.
- Mark a task complete only when its acceptance checks pass.

An agent MUST NOT:

- Redesign service boundaries.
- introduce Kafka, Kubernetes, Temporal, Redis, or another shared dependency;
- create cross-schema database queries or foreign keys;
- send media bytes through RabbitMQ;
- bypass human approval;
- let a feature branch change another plan's files;
- weaken signature, retention, idempotency, or webhook validation rules;
- add true video generation before the deterministic MVP path passes.

## Shared engineering conventions

### Python services

- Python 3.12 after the compatibility spike confirms support.
- Package layout: `services/<name>/src/oryn_<name>/`.
- Tests: `services/<name>/tests/`.
- Service configuration: Pydantic settings, loaded from environment.
- Database: SQLAlchemy 2 and Alembic in the service directory.
- HTTP: FastAPI/Uvicorn only for services that expose HTTP.
- Messaging: the frozen `packages/platform_py` wrapper over `aio-pika`.
- Formatting/lint: Ruff.
- Types: mypy.
- Tests: Pytest and pytest-asyncio.
- Timestamps: timezone-aware UTC.
- IDs: UUIDv7 where available, otherwise ULID; never auto-increment across
  service boundaries.

### TypeScript dashboard

- Next.js App Router with strict TypeScript.
- API types generated into an owned dashboard path from the frozen OpenAPI
  document.
- TanStack Query for server-state polling/mutation.
- Vitest for logic/components and Playwright for the approval flow.
- No provider or B2 credentials in browser bundles.

### Commits

Use small commits with one of these prefixes:

```text
plan-1(edge): ...
plan-1(workflow): ...
plan-1(platform): ...
plan-2(generation): ...
plan-2(assembly): ...
plan-3(provenance): ...
plan-3(delivery): ...
plan-3(dashboard): ...
```

Do not mix formatting of unrelated files into a functional commit.

## Definition of ready for parallel work

The three feature branches may start only when:

- [ ] `foundation/contracts-v1` is merged into `integration`.
- [ ] Frozen JSON Schemas and Python contract models compile.
- [ ] The message envelope round-trips through a unit test.
- [ ] The state enum and transition names match `shared-contracts.md`.
- [ ] PostgreSQL and RabbitMQ base services start locally.
- [ ] Each feature branch is created from the same integration SHA.
- [ ] That SHA is written at the top of each `plan-N.md`.

## Definition of done for a workstream

A workstream is done only when:

- [ ] Every P0 task in its plan is complete.
- [ ] Its service/unit/integration tests pass without live credentials.
- [ ] Its Docker images build.
- [ ] Its integration Compose and environment fragments are present.
- [ ] It emits/consumes only frozen contracts.
- [ ] No owned-path violations appear in the branch diff.
- [ ] The handoff document lists migrations, environment keys, commands run,
      test results, known issues, and the final commit SHA.
- [ ] The branch is rebased or merged onto the latest `integration` and its
      checks still pass.

## Status board

Feature branches may update only their own row.

| Workstream | Branch | Status | Handoff |
|---|---|---|---|
| Plan 1 | `feat/plan-1-control-plane` | Not started | `docs/handoffs/plan-1.md` |
| Plan 2 | `feat/plan-2-media-pipeline` | Not started | `docs/handoffs/plan-2.md` |
| Plan 3 | `feat/plan-3-trust-delivery-ui` | Not started | `docs/handoffs/plan-3.md` |

