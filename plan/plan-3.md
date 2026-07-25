# Plan 3 — Provenance Service, Delivery Service, and dashboard

**Owner:** Team member 3

**Branch:** `feat/plan-3-trust-delivery-ui`

**Base integration SHA:** `feda24e4ece8f76d862c34769bff248f52047dff` (main; integration foundation unavailable)

**Estimated effort:** 12–15 focused developer-days

## 1. Outcome

Deliver the trust and presentation plane:

- prepare an exact provenance candidate for review;
- bind approval to the candidate hash;
- create and verify an Ed25519-signed canonical manifest;
- publish approved packages to an Object-Lock-enabled B2 bucket;
- trigger exactly-once-effect Slack delivery from a signed B2 completion-marker
  event;
- provide the reviewer dashboard for preview, verification, approval,
  rejection, retry, and stage visibility.

This workstream does not own GitHub ingress, run-state transitions, media
generation, or FFmpeg assembly. The dashboard calls only the frozen Edge API.

## 2. Required reading

- [`README.md`](./README.md)
- [`shared-contracts.md`](./shared-contracts.md)
- [`merge-plan.md`](./merge-plan.md)
- [`docs/Oryn_Microservices_Base_Plan.md`](../docs/Oryn_Microservices_Base_Plan.md),
  especially sections 7.5, 7.6, 8.2, 9, 11.3, 12, 17–23
- [`ADR-003`](../docs/architecture/ADR-003-data-and-object-storage.md)
- [`ADR-004`](../docs/architecture/ADR-004-provenance-signing.md)
- [`ADR-006`](../docs/architecture/ADR-006-deployment-platform.md)

## 3. Exclusive path ownership

May edit:

```text
services/provenance/**
services/delivery/**
apps/dashboard/**
tests/fixtures/provenance/**
infra/compose/fragments/plan-3.yaml
infra/env/plan-3.env.example
docs/handoffs/plan-3.md
docs/handoffs/plan-3-contract-proposal-*.md
plan/plan-3.md
```

Must not edit:

```text
services/edge/**
services/workflow/**
services/generation/**
services/assembly/**
packages/contracts/**
packages/platform_py/**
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
oryn.provenance.prepare.requested.v1
oryn.provenance.finalize.requested.v1
oryn.publication.requested.v1
Backblaze B2 Event Notification webhook for _events/ marker objects
Frozen Edge HTTP/OpenAPI API from shared-contracts.md
```

### Produces

```text
oryn.provenance.prepared.v1
oryn.provenance.prepare.failed.v1
oryn.provenance.finalized.v1
oryn.provenance.finalize.failed.v1
oryn.publication.completed.v1
oryn.publication.failed.v1
oryn.notification.completed.v1
```

The dashboard does not consume RabbitMQ.

## 5. Required implementation layout

```text
services/
├── provenance/
│   ├── pyproject.toml
│   ├── Dockerfile
│   ├── alembic.ini
│   ├── migrations/
│   ├── src/oryn_provenance/
│   │   ├── main.py
│   │   ├── config.py
│   │   ├── consumers.py
│   │   ├── storage.py
│   │   ├── domain/
│   │   │   ├── candidate.py
│   │   │   ├── manifest.py
│   │   │   ├── canonical.py
│   │   │   ├── signing.py
│   │   │   └── verification.py
│   │   └── persistence/
│   └── tests/
├── delivery/
│   ├── pyproject.toml
│   ├── Dockerfile
│   ├── alembic.ini
│   ├── migrations/
│   ├── src/oryn_delivery/
│   │   ├── main.py
│   │   ├── config.py
│   │   ├── consumers.py
│   │   ├── api/webhooks_b2.py
│   │   ├── storage/
│   │   │   ├── draft.py
│   │   │   ├── published.py
│   │   │   └── retention.py
│   │   ├── notifications/
│   │   │   ├── base.py
│   │   │   ├── slack.py
│   │   │   └── fake.py
│   │   └── persistence/
│   └── tests/
apps/
└── dashboard/
    ├── package.json
    ├── Dockerfile
    ├── next.config.*
    ├── src/
    │   ├── app/
    │   │   ├── login/
    │   │   ├── runs/
    │   │   │   ├── page.tsx
    │   │   │   └── [runId]/page.tsx
    │   ├── components/
    │   ├── lib/api/
    │   │   ├── generated/
    │   │   └── client.ts
    │   └── test/
    └── e2e/
tests/fixtures/provenance/
├── keys/
├── manifests/
├── artifacts/
└── README.md
```

Test private keys MUST be obviously marked fixtures and MUST NOT be reused in
any deployed environment.

## 6. Implementation tasks

### P3-01 — service skeletons and private storage interfaces

- [ ] Create independent Provenance and Delivery packages/Dockerfiles.
- [ ] Install frozen contracts/platform packages.
- [ ] Create service-local schemas:
      `oryn_provenance`, `oryn_delivery`.
- [ ] Add structured logging, traces, liveness, readiness, and migrations.
- [ ] Define storage interfaces around streaming `get`, `put`, `head`, `copy`,
      retention read/write, and presigned GET.
- [ ] Provide filesystem/in-memory fakes for normal tests.
- [ ] Never load the signing private key in Delivery.
- [ ] Never give Provenance published-bucket write permissions.

### P3-02 — Provenance persistence and idempotent consumers

Implement:

```text
manifests
signing_keys                 # public metadata only
verification_attempts
inbox_messages
outbox_events
```

Requirements:

- [ ] Unique prepare/finalize idempotency keys.
- [ ] Store candidate and final hashes/URIs/status/timestamps.
- [ ] Store public key ID/fingerprint, never private material.
- [ ] Use inbox/outbox and ack after commit.
- [ ] Duplicate prepare/finalize reconciles stored outputs and does not create a
      different signature/package.

### P3-03 — candidate manifest construction

On `oryn.provenance.prepare.requested.v1`:

1. Validate the frozen contract.
2. Fetch the source snapshot, every artifact, and every Genblaze manifest.
3. Stream and recompute each SHA-256; compare to `ArtifactRef`.
4. Validate run/source/commit consistency.
5. Sort arrays by stable identifiers where semantic order is not defined.
6. Build `oryn.manifest.v1` candidate without approval/proof.
7. Canonicalize the candidate payload using the selected RFC 8785-compatible
   implementation.
8. Compute `candidate_payload_sha256`.
9. Write:
   `runs/<run_id>/provenance/manifest.candidate.json`.
10. Emit `oryn.provenance.prepared.v1`.

Candidate requirements:

- [ ] Source contains repository, release ID/tag/URL, resolved commit SHA,
      release snapshot hash, and delivery ID.
- [ ] Pipeline contains Oryn policy version and application source commit.
- [ ] Steps record safe provider/model/parameter evidence and reference hashed
      Genblaze manifests.
- [ ] Artifacts include their final hashes/media metadata.
- [ ] Candidate contains no approval and no signature proof.
- [ ] Candidate JSON shown in the dashboard is byte-for-byte the object whose
      payload hash is approved.

Any artifact mismatch emits `ARTIFACT_HASH_MISMATCH`; no candidate is emitted.

### P3-04 — canonicalization and test vectors

- [ ] Select one maintained RFC 8785-compatible Python library after the
      compatibility spike.
- [ ] Pin it in the lockfile.
- [ ] Add official/library test vectors plus Oryn-specific Unicode, number,
      ordering, and escaping cases.
- [ ] Expose one function:

```text
canonicalize_json(value) -> bytes
```

- [ ] Prohibit NaN, Infinity, duplicate JSON keys, naive timestamps, and binary
      floats in signed money fields.
- [ ] The same parsed payload produces identical bytes across repeated runs.
- [ ] Record canonicalization name/version in proof.

Do not create an informal `json.dumps(sort_keys=True)` substitute and label it
RFC 8785.

### P3-05 — Ed25519 key loading and signing

- [ ] Load the private key from `ORYN_ED25519_PRIVATE_KEY` or an injected signer
      interface.
- [ ] Validate it at startup without logging it.
- [ ] Derive/validate public key and stable configured `key_id`.
- [ ] Compute and expose public key fingerprint.
- [ ] Use Python `cryptography` Ed25519 primitives.
- [ ] Zero/limit unnecessary private byte copies where the runtime permits.
- [ ] Provide a fake/test signer using fixture keys.

No key-generation endpoint exists in the service.

### P3-06 — approval-bound finalization

On `oryn.provenance.finalize.requested.v1`:

1. Require approval decision `approved`.
2. Require approval candidate hash equals command candidate hash.
3. Refetch the candidate object and rebuild/revalidate its canonical hash.
4. Refetch/revalidate artifact hashes or use a just-created verification record
   within a narrowly configured freshness window; default is refetch.
5. Fail if any candidate/artifact field changed.
6. Add immutable approval fields:
   approval ID, reviewer ID, decision, decision time, candidate hash.
7. Canonicalize the final payload.
8. Compute `final_payload_sha256`.
9. Sign the canonical final payload bytes with Ed25519.
10. Build the envelope containing `payload` and `proof`.
11. Immediately verify with the derived public key.
12. Write `manifest.json` and detached `manifest.sig`.
13. Emit `oryn.provenance.finalized.v1`.

The detached signature is raw Ed25519 signature bytes encoded as documented
Base64 in JSON/text form. The exact representation MUST be tested and stated in
the manifest schema/handoff.

### P3-07 — verifier

Implement a reusable verification library and service operation:

1. Validate manifest schema.
2. Resolve `key_id` to a trusted public key.
3. Canonicalize `payload`.
4. Compare payload digest.
5. Verify Ed25519 signature.
6. Fetch/recompute each artifact hash.
7. Verify source, approval, and required references.
8. Return structured result with per-check status.

Stable result categories:

```text
VALID
INVALID_SCHEMA
UNKNOWN_KEY
INVALID_SIGNATURE
ARTIFACT_HASH_MISMATCH
ARTIFACT_UNAVAILABLE
INVALID_APPROVAL
```

- [ ] A modified byte in MP4 fails.
- [ ] A modified manifest field fails.
- [ ] A different public key fails.
- [ ] A valid manifest verifies offline with fixture artifacts.

Keep the library separable so a future `oryn verify` CLI can reuse it.

### P3-08 — Delivery persistence and publication idempotency

Implement:

```text
publications
b2_events
delivery_attempts
inbox_messages
outbox_events
```

Requirements:

- [ ] Unique publication `idempotency_key`.
- [ ] Unique B2 `event_id`.
- [ ] Publication records expected object key/hash/retention.
- [ ] Notification effect uniqueness covers `(publication_id, channel,
      destination_hash)`.
- [ ] Statuses distinguish `STARTED`, `OBJECTS_READY`, `MARKER_WRITTEN`,
      `COMPLETED`, `FAILED`.
- [ ] Resume from the last verified status after crash.

### P3-09 — immutable B2 publication

On `oryn.publication.requested.v1`:

1. Validate contract and idempotency.
2. Verify the signed manifest and all draft artifact hashes.
3. Derive destination prefix exactly from `shared-contracts.md`.
4. Upload/copy each package object with expected content type/hash.
5. Set requested retention on every published object.
6. Read back `head` and retention metadata for every object.
7. Confirm expected hash, size, retention mode, and retain-until.
8. Commit publication status `OBJECTS_READY`.
9. Write `_events/<publication_id>.json` last with package prefix, manifest hash,
   expected object count, and completion timestamp.
10. Confirm marker retention and hash.
11. Emit `oryn.publication.completed.v1`.

Rules:

- [ ] Never overwrite a published key.
- [ ] An existing destination key is accepted only when its hash and retention
      exactly match.
- [ ] Rejected/unapproved commands cannot pass signed-manifest approval
      validation.
- [ ] Compliance retain-until is never shortened.
- [ ] Draft bucket has no default Object Lock.
- [ ] Published bucket is private and Object-Lock-enabled before use.
- [ ] Publication code does not create/reconfigure bucket policy at runtime.

### P3-10 — B2 Event Notification webhook

Implement Delivery HTTP endpoint `POST /webhooks/b2`:

1. Preserve raw request bytes.
2. Require and parse `X-Bz-Event-Notification-Signature` version `v1`.
3. Compute HMAC-SHA256 with configured 32-character signing secret.
4. Compare in constant time before JSON parsing.
5. Validate payload version and bounded event count/size.
6. Filter object-created events to `_events/`.
7. Insert unseen `eventId` rows transactionally.
8. Queue/store notification work.
9. Return `200` within three seconds, before Slack network calls.

Behavior:

- Duplicate B2 event returns `200` and creates no duplicate effect.
- Invalid signature returns `401/403`.
- Valid irrelevant event returns `200`.
- Marker event before a readable publication record is retained for bounded
  retry/reconciliation, not discarded.
- Unknown future event fields/types are safely ignored unless they affect the
  bound marker contract.

### P3-11 — Slack and changelog delivery

Define notification adapter:

```text
send(publication_view, idempotency_key) -> DeliveryResult
```

- [ ] Implement deterministic fake.
- [ ] Implement Slack Incoming Webhook with timeout, bounded retry, and safe
      response handling.
- [ ] Message includes project/tag, short release summary, verification status,
      and dashboard/publication link.
- [ ] Do not expose private raw B2 URI when the audience cannot access it; use
      an Edge/dashboard link.
- [ ] Store only a hash of destination URL.
- [ ] Emit `oryn.notification.completed.v1` once.
- [ ] On exhaustion, record `NOTIFICATION_FAILED`; publication remains
      published.

Changelog adapter is P1 and MUST reuse the notification interface.

### P3-12 — dashboard foundation and generated API

- [ ] Create Next.js App Router project with strict TypeScript.
- [ ] Use the active Node LTS pinned in `.nvmrc` or owned package metadata.
- [ ] Generate API types/client under
      `apps/dashboard/src/lib/api/generated/` from Plan 1 OpenAPI.
- [ ] Until Plan 1 API is available, use a checked-in dashboard-owned mock
      fixture matching `RunView`; do not invent fields.
- [ ] Add TanStack Query provider.
- [ ] Centralize fetch credentials, CSRF token, request ID, and problem-details
      parsing.
- [ ] No server secret is exposed through `NEXT_PUBLIC_*`.

If Plan 1 OpenAPI changes incompatibly, stop and use the contract-proposal
process rather than hand-editing generated types.

### P3-13 — login and run list

- [ ] Login page starts GitHub OAuth through Edge.
- [ ] Run list shows repository, tag, commit short SHA, state, progress, cost,
      created time, and failure badge.
- [ ] Filter by project/state/tag.
- [ ] Cursor-based next/previous or load-more behavior.
- [ ] Poll every 2–3 seconds only while the page has nonterminal runs.
- [ ] Stop polling when hidden where supported.
- [ ] Render empty, loading, unauthenticated, forbidden, and API-error states.

### P3-14 — run detail and stage timeline

Show:

- source repository, tag, exact commit, release link;
- current state/version and stage timeline;
- each step state/provider/model/attempt/duration/cost;
- explicit fallback transitions;
- safe failure code/message;
- artifact list;
- video preview, hero image, narration;
- candidate manifest and candidate hash;
- final signature/key/verification after finalization;
- approval identity/time after decision;
- publication/notification state.

Use short-lived artifact download URLs. Never use B2 credentials in the browser.

### P3-15 — approve, reject, retry, and verify UX

Approval:

- [ ] Enabled only in `AWAITING_APPROVAL`.
- [ ] Require reviewer to have loaded the candidate hash.
- [ ] Send current `state_version`, candidate hash, and a new idempotency key.
- [ ] Disable immediately while pending.
- [ ] Treat duplicate response as success.
- [ ] On `409`, refetch and explain stale review.

Rejection:

- [ ] Require nonempty reason and confirmation.
- [ ] Send the same concurrency/idempotency controls.

Retry/cancel:

- [ ] Show only when the frozen state permits.
- [ ] Require confirmation for retry that may incur provider cost.

Verification:

- [ ] Preapproval verification shows candidate artifact-hash status.
- [ ] Post-finalization verification shows signature plus all artifact hashes.
- [ ] Clearly distinguish `unknown/unavailable` from `invalid`.

### P3-16 — accessibility and error safety

- [ ] Keyboard operable controls.
- [ ] Visible focus.
- [ ] Semantic progress/state text, not color alone.
- [ ] Caption/subtitle availability on preview where artifact supports it.
- [ ] Dialog focus management.
- [ ] `aria-live` for state/verification changes without excessive announcements.
- [ ] Safe errors never render raw provider/webhook/storage responses.
- [ ] Responsive layout usable on a judge's laptop.

### P3-17 — integration fragments and handoff

Create:

```text
infra/compose/fragments/plan-3.yaml
infra/env/plan-3.env.example
docs/handoffs/plan-3.md
```

Compose fragment processes:

```text
provenance
provenance-outbox-relay
delivery
delivery-outbox-relay
dashboard
mock-slack                         # development profile only
```

Environment fragment:

```text
PROVENANCE_DATABASE_URL
DELIVERY_DATABASE_URL
ORYN_RABBITMQ_URL
B2_KEY_ID
B2_APP_KEY
B2_REGION
B2_DRAFT_BUCKET
B2_PUBLISHED_BUCKET
B2_EVENT_SIGNING_SECRET
ORYN_ED25519_PRIVATE_KEY
ORYN_SIGNING_KEY_ID
SLACK_WEBHOOK_URL
ORYN_EDGE_BASE_URL
NEXT_PUBLIC_ORYN_APP_NAME
```

No secret values appear in examples.

## 7. Test plan

### Provenance unit

- [ ] RFC 8785 compatibility vectors pass.
- [ ] Candidate order is stable.
- [ ] Candidate hash changes for any source/artifact/provider evidence change.
- [ ] Valid Ed25519 sign/verify.
- [ ] Modified payload/signature/key fails.
- [ ] Finalization rejects approval for a different candidate hash.
- [ ] Finalization rejects an artifact changed after review.
- [ ] Private key never appears in serialization/log capture.

### Provenance integration

- [ ] Prepare duplicate produces one candidate.
- [ ] Finalize duplicate reuses one final manifest/signature.
- [ ] Crash after object write/before ack reconciles.
- [ ] All emitted events validate frozen schemas.
- [ ] Offline verifier detects modified fixture artifact.

### Delivery unit/integration

- [ ] Publication uploads package objects before marker.
- [ ] Every object hash and retention is checked.
- [ ] Existing matching object resumes; mismatch fails.
- [ ] Duplicate publication command causes one marker/publication.
- [ ] Official/local B2 HMAC fixture passes.
- [ ] Signature checked before parsing.
- [ ] Duplicate B2 event creates one Slack effect.
- [ ] B2 endpoint returns before fake Slack delay.
- [ ] Notification failure does not undo published status.

### Dashboard

- [ ] Generated client compiles under strict TypeScript.
- [ ] Run list loading/empty/error/filter behavior.
- [ ] Timeline renders out-of-order completed steps correctly from RunView.
- [ ] Approve sends exact state version/candidate hash/idempotency key.
- [ ] Stale approval refetches.
- [ ] Reject requires reason.
- [ ] Verification invalid/unknown/unavailable states are distinct.
- [ ] No secrets in built browser bundle.

### Playwright within owned dashboard

Using a mock Edge server:

1. Login/allowlisted session.
2. Open awaiting run.
3. Preview artifact and candidate.
4. Verify candidate.
5. Approve once despite double click.
6. Observe signing/publishing/published states via mocked polling.
7. Observe final signature and Slack delivery status.

### Manual B2/Slack gate

- [ ] Dedicated draft and published buckets.
- [ ] Published bucket Object Lock enabled with deliberately short safe demo
      retention.
- [ ] Event Notification access/rule confirmed on `_events/`.
- [ ] One marker produces one signed webhook and one Slack message.
- [ ] Attempted delete of locked manifest fails.
- [ ] Record bucket policy/retention without credentials in handoff.

Manual tests are skipped by default.

## 8. P0 completion gate

- [ ] P3-01 through P3-17 complete; changelog adapter may remain P1.
- [ ] Provenance, Delivery, and dashboard images build.
- [ ] Normal tests pass without B2/Slack/signing production credentials.
- [ ] Candidate review hash is cryptographically bound to final approval.
- [ ] Modified manifest/artifact tests fail verification.
- [ ] Publication marker is always written last.
- [ ] Duplicate B2 event causes one notification effect.
- [ ] Dashboard approval request matches frozen HTTP contract.
- [ ] Handoff and integration fragments are complete.

## 9. Handoff format

`docs/handoffs/plan-3.md` MUST contain:

```text
Base integration SHA
Final feature SHA
Actual file layout
Database migrations and schema names
Service/dashboard start commands
Environment variables
Events consumed and produced
Canonicalization library/version/test-vector result
Signature and detached-signature encoding
Public key ID/fingerprint procedure
B2 object/marker/retention behavior
Dashboard generated-client source/digest
Commands run
Test counts/results
Manual B2/Slack results, if run
Known limitations
Contract proposals, if any
Integration steps required
```
