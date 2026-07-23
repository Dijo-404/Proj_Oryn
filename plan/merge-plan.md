# Oryn deterministic branch and merge plan

**Owner:** Integration owner
**Goal:** Merge all three workstreams without silently changing contracts,
overwriting another owner's work, or discovering integration gaps only at the
end.

This is a procedure, not a suggestion. Deviations MUST be recorded in the final
integration handoff.

## 1. Preconditions

- `main` contains the architecture and `plan/` documents.
- The worktree is clean before creating integration branches.
- Every developer uses the same remote and can fetch `integration`.
- CI or local commands can run PostgreSQL and RabbitMQ containers.
- Secrets are configured outside Git and are not needed for normal tests.

## 2. Create the integration branch

The integration owner creates and pushes:

```bash
git switch main
git pull --ff-only
git switch -c integration
git push -u origin integration
```

If `integration` already exists, inspect it and use the existing branch. Do not
force-push a shared integration branch.

Record the initial integration SHA:

```bash
git rev-parse HEAD
```

## 3. Contract-foundation checkpoint

Team member 1 creates:

```bash
git fetch origin
git switch -c foundation/contracts-v1 origin/integration
```

Only F-01 through F-05 from [`plan-1.md`](./plan-1.md) are implemented.

### Foundation PR gate

The PR may merge only when:

- [ ] Diff contains only Plan 1 foundation-owned paths.
- [ ] Every contract in [`shared-contracts.md`](./shared-contracts.md) has JSON
      Schema and Pydantic coverage.
- [ ] Plan 2 successfully parses its command/completion examples with the
      package.
- [ ] Plan 3 successfully parses its command/completion examples with the
      package.
- [ ] RabbitMQ envelope round-trip, invalid-message DLQ, outbox resume, and
      inbox duplicate tests pass.
- [ ] PostgreSQL/RabbitMQ base containers are healthy.
- [ ] No Edge/Workflow business feature was smuggled into the foundation PR.

Merge the PR into `integration` with a merge commit or the repository's standard
non-destructive PR method. Record the merge SHA as `CONTRACT_BASE_SHA`.

After this merge, `packages/contracts/**` is frozen. Any later contract change
requires a dedicated contract PR and coordinated consumer-first deployment
plan.

## 4. Create the three feature branches

Each owner independently runs:

```bash
git fetch origin
git switch -c <branch-name> origin/integration
git rev-parse HEAD
```

Branch names:

```text
feat/plan-1-control-plane
feat/plan-2-media-pipeline
feat/plan-3-trust-delivery-ui
```

The printed SHA MUST equal `CONTRACT_BASE_SHA` and MUST replace
`WRITE_SHA_HERE_BEFORE_STARTING` in that owner's `plan-N.md`.

Do not create feature branches before the contract foundation is merged.

## 5. Parallel-work rules

### 5.1 Before every commit

Run:

```bash
git status --short
git diff --check
git diff --name-only origin/integration...HEAD
```

Confirm every changed path belongs to the current plan. Generated files are not
an exception.

### 5.2 Syncing from integration

Fetch integration at least daily and before opening/updating the PR:

```bash
git fetch origin
git merge --no-edit origin/integration
```

Using a merge avoids rewriting a shared feature branch. A team may use rebase
only when the branch has a single owner and repository policy allows it.

After syncing, rerun the workstream tests. Do not resolve a contract conflict by
choosing `ours` or `theirs`; stop and involve the integration owner.

### 5.3 Cross-workstream dependency

Use one of:

- frozen contract model;
- fake message producer/consumer;
- fake HTTP server generated from the frozen OpenAPI;
- storage/provider/notifier adapter;
- uniquely named contract proposal.

Do not import another service's code or database model to unblock a branch.

### 5.4 Updating plan status

An owner may mark checkboxes only in its own `plan-N.md`. The integration owner
updates the status board in `plan/README.md` from the three handoff files.
Feature branches do not edit `plan/README.md`.

## 6. Feature PR requirements

Every PR description and `docs/handoffs/plan-N.md` MUST include:

- base integration SHA;
- final feature SHA;
- list of owned paths changed;
- service processes and exact start commands;
- migrations and schema names;
- environment variable names, with no values;
- events/API consumed and produced;
- commands run and summarized test results;
- Docker image build results;
- known limitations;
- manual live tests, clearly separated from default tests;
- contract proposals or explicit statement `None`;
- exact integration fragment paths.

### Automated/maintainer path audit

Compare the PR file list to ownership in [`README.md`](./README.md).

If one workstream changed another's path:

1. Block the PR.
2. Move the change into the correct owner's branch or a dedicated integration
   PR.
3. Do not merge first and clean up later.

## 7. Merge order

Recommended order:

1. `feat/plan-1-control-plane`
2. `feat/plan-2-media-pipeline`
3. `feat/plan-3-trust-delivery-ui`
4. `integration/wiring`

Why:

- Plan 1 provides the live OpenAPI/control behavior.
- Plan 2 connects the generation and assembly commands/results.
- Plan 3 can regenerate/check its dashboard client against the merged OpenAPI
  and connects final trust/delivery stages.
- Root Compose, CI, Railway, E2E, and documentation wiring are intentionally
  deferred to a single owner.

Plan 1 and Plan 2 have no legitimate overlapping feature paths and could be
merged in either order, but the fixed order is easier to reproduce.

## 8. Gate after each feature merge

After each merge to `integration`:

```bash
git switch integration
git pull --ff-only
git status --short
```

Then run:

1. Contract/platform tests.
2. Newly merged service tests.
3. All previously merged service tests.
4. Docker builds for affected services.
5. Contract producer/consumer fixture validation.

If a gate fails:

- Fix forward on a small branch from `integration`.
- Prefer reverting the merge through the hosting provider if the break cannot
  be fixed quickly and safely.
- Never rewrite or force-push `integration`.
- Never weaken a contract test merely to make integration green.

## 9. Integration/wiring branch

After all three feature branches pass their own gates:

```bash
git fetch origin
git switch -c integration/wiring origin/integration
```

Only the integration owner edits shared/root paths on this branch.

### I-01 — combine Compose fragments

Create root `compose.yaml` from:

```text
infra/compose/base/**
infra/compose/fragments/plan-1.yaml
infra/compose/fragments/plan-2.yaml
infra/compose/fragments/plan-3.yaml
```

Requirements:

- [ ] One PostgreSQL service and one RabbitMQ service.
- [ ] Separate database URLs/roles/schemas per application service.
- [ ] Queue-specific Generation worker commands.
- [ ] Separate outbox relay processes or clearly documented combined process.
- [ ] Health checks and dependency readiness.
- [ ] Development fake-provider and fake-Slack profiles.
- [ ] Stretch-video worker disabled by default.
- [ ] No secrets or real bucket/provider values.
- [ ] Application startup tolerates dependency connection delay; Compose
      `depends_on` is not treated as readiness.

### I-02 — combine environment fragments

Create root `.env.example` from:

```text
infra/env/plan-1.env.example
infra/env/plan-2.env.example
infra/env/plan-3.env.example
```

Requirements:

- [ ] Deduplicate identical names.
- [ ] Group by service.
- [ ] Explain required/optional/development-only.
- [ ] Leave all secrets blank.
- [ ] Provide safe local non-secret defaults where possible.
- [ ] Never copy a developer's `.env`.

### I-03 — root developer commands

Create/update root `Makefile` or equivalent documented commands:

```text
setup
infra-up
migrate
services-up
test-unit
test-contract
test-integration
test-e2e
lint
typecheck
build
down
```

Commands MUST fail on errors and MUST NOT hide failed service tests.

### I-04 — OpenAPI/dashboard regeneration

1. Export the merged Edge OpenAPI deterministically.
2. Generate the dashboard API client into its Plan 3-owned generated path.
3. Confirm no manual edits exist in generated output.
4. Run strict TypeScript compilation and dashboard tests.
5. Record the OpenAPI digest in the final handoff.

If regeneration changes API semantics, stop. Do not patch the dashboard around
an undocumented difference.

### I-05 — CI

Create GitHub Actions workflows with path-aware jobs:

- contracts/platform;
- Plan 1 services;
- Plan 2 services plus real FFmpeg fixture;
- Plan 3 services/dashboard;
- Docker builds;
- integrated fake-provider E2E.

Live provider/B2/Slack tests are manual and secret-gated. Pull requests MUST NOT
spend provider credits.

### I-06 — Railway/demo configuration

Add one hosted service per required HTTP/worker process. Use private networking
for PostgreSQL/RabbitMQ/internal service communication. Configure public domains
only for dashboard, Edge, and Delivery's B2 webhook endpoint.

Do not put credentials in configuration committed to Git. Document Railway
service-to-directory/start-command mapping.

### I-07 — integrated E2E tests

`tests/e2e/**` is created only here.

Implement at minimum:

#### E2E-01 happy path

```text
signed GitHub fixture
-> one run
-> fake script
-> parallel fake image/voice/score
-> real FFmpeg MP4
-> provenance candidate
-> approval through Edge
-> signed final manifest
-> fake immutable publication
-> signed fake B2 marker webhook
-> one fake Slack message
-> PUBLISHED
```

Assertions:

- exact state order;
- one effect per idempotency key;
- valid final MP4;
- candidate hash matches approved hash;
- final signature and all hashes valid;
- publication follows approval;
- marker written after package objects;
- one Slack effect.

#### E2E-02 duplicate delivery

Send the same GitHub delivery twice. Assert one run and one script provider
call.

#### E2E-03 forced fallback

Fake primary image provider fails. Assert fallback succeeds, both attempts are
visible, and run publishes.

#### E2E-04 rejection

Reject candidate. Assert terminal `REJECTED`, no final signature, publication,
marker, or Slack.

#### E2E-05 integrity failure

Modify the assembled MP4 after candidate creation. Assert finalization or
publication fails `ARTIFACT_HASH_MISMATCH`.

#### E2E-06 stale approval

Approve with stale state version or wrong candidate hash. Assert `409` and no
finalize command.

#### E2E-07 duplicate B2 event

Send the same valid signed marker event twice. Assert one Slack effect.

### I-08 — documentation

Update root README with:

- product summary;
- architecture link;
- local prerequisites;
- fake-provider quick start;
- migrations/start commands;
- test commands;
- live integration setup references;
- verification behavior;
- known MVP limitations.

Do not duplicate the full architecture; link to it.

## 10. Final integrated acceptance gate

### Static/build

- [ ] All Markdown/local links validate.
- [ ] Ruff, mypy, frontend lint, and strict TypeScript pass.
- [ ] Every service/dashboard image builds.
- [ ] No secret-scanner findings.
- [ ] No branch-owned integration fragment was lost.

### Contracts

- [ ] All events validate frozen v1 schemas.
- [ ] No service imports another service.
- [ ] No service reads another schema.
- [ ] OpenAPI client regenerates without uncommitted changes.

### Runtime

- [ ] Local stack starts from a clean environment.
- [ ] Migrations complete for all six service schemas.
- [ ] Health/readiness endpoints behave correctly.
- [ ] RabbitMQ queues/exchanges/DLQs match the frozen topology.
- [ ] E2E-01 through E2E-07 pass.
- [ ] Restarting consumers does not duplicate effects.

### Security/integrity

- [ ] GitHub and B2 signatures verify over raw bytes before parsing.
- [ ] Invalid signatures create no domain work.
- [ ] Approval binds candidate hash and state version.
- [ ] Private signing key appears only in Provenance secret scope.
- [ ] Browser bundle contains no secrets.
- [ ] Modified manifest/asset fails verification.
- [ ] No publication request exists without approval.

### Manual demo environment

- [ ] Exact Genblaze/provider versions/models frozen.
- [ ] Dedicated B2 draft/published buckets configured.
- [ ] Published bucket Object Lock/retention verified.
- [ ] B2 Event Notification rule watches `_events/`.
- [ ] One live primary failure reaches fallback.
- [ ] One marker reaches Slack once.
- [ ] Locked manifest deletion fails.
- [ ] Two consecutive full demo rehearsals succeed.

## 11. Conflict handling

Expected merge result is no source conflict because paths are exclusive.

If a conflict occurs:

1. Stop and identify which ownership rule was violated.
2. Compare both branches to `CONTRACT_BASE_SHA`.
3. Preserve both implementations in their owned locations.
4. Move root/shared wiring to `integration/wiring`.
5. For generated OpenAPI/client files, regenerate from the merged source; do not
   hand-merge.
6. For migrations, keep each service's migration chain independent.
7. For contracts, open a dedicated contract decision; never pick one side.
8. Rerun the affected workstream and E2E gates.

Do not use broad conflict resolutions such as `git checkout --ours .` or
`git checkout --theirs .`.

## 12. Final merge to main

When the integrated acceptance gate passes:

1. Freeze feature work.
2. Record final integration SHA, images, package locks, model policy, OpenAPI
   digest, and public key ID.
3. Open `integration -> main` PR.
4. Require one reviewer from each workstream.
5. Run the full non-live CI suite.
6. Merge without rewriting history.
7. Tag the demo baseline.
8. Delete feature branches only after main and the demo deployment are
   confirmed.
