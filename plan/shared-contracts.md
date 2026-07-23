# Oryn frozen shared contracts v1

**Status:** Contract baseline for the three parallel workstreams

This file is the human-readable contract. During the foundation checkpoint,
Plan 1 creates equivalent JSON Schemas and Python models under
`packages/contracts/`. Those generated/implemented schemas become the
machine-enforced source of truth. If prose and schema differ, stop and resolve
the difference in the foundation PR before feature branches begin.

## 1. Universal rules

- Wire format is UTF-8 JSON.
- Field names are `snake_case`.
- Timestamps are RFC 3339 UTC strings with a `Z` suffix.
- SHA-256 values are 64-character lowercase hexadecimal strings without a
  `sha256:` prefix.
- Currency is integer micro-US-dollars in `cost_microusd`; never use JSON
  floating point for money.
- Cross-service IDs are nonempty strings containing UUIDv7 or ULID values.
- B2 references use `b2://<bucket>/<object-key>`. Presigned URLs MUST NOT appear
  in events or database records.
- `null` is allowed only where explicitly marked optional.
- Events and commands MUST NOT contain credentials, authorization headers,
  private keys, raw provider responses, or binary media.
- Event schemas use `additionalProperties: false`.
- Consumers MUST ignore message types they did not bind to; they MUST dead-letter
  an invalid message of a bound type.

## 2. Message envelope

Every RabbitMQ message has this shape:

```json
{
  "specversion": "1.0",
  "id": "01J00000000000000000000000",
  "type": "oryn.release.detected.v1",
  "source": "edge-service",
  "subject": "run/01900000-0000-7000-8000-000000000000",
  "time": "2026-07-23T10:15:30.123Z",
  "datacontenttype": "application/json",
  "correlation_id": "01900000-0000-7000-8000-000000000000",
  "causation_id": "01J00000000000000000000001",
  "traceparent": "00-00000000000000000000000000000000-0000000000000000-01",
  "attempt": 1,
  "data": {}
}
```

Rules:

- `id` is unique for one logical message.
- A broker retry keeps the same `id` and increments `attempt`.
- A newly emitted consequence gets a new `id` and uses the input `id` as
  `causation_id`.
- `correlation_id` is the run ID after a run exists; for
  `oryn.release.detected.v1`, it is the delivery ID.
- `subject` is `delivery/<delivery_id>` before a run exists and
  `run/<run_id>` afterward.
- `source` is one of `edge-service`, `workflow-service`,
  `generation-service`, `assembly-service`, `provenance-service`, or
  `delivery-service`.
- `traceparent` is optional only when the upstream request had no trace; emit a
  new trace for all new work.

## 3. Shared value objects

### 3.1 ArtifactRef

```json
{
  "artifact_id": "01900000-0000-7000-8000-000000000010",
  "kind": "release_video",
  "uri": "b2://oryn-drafts-dev/runs/0190/assembly/release.mp4",
  "sha256": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
  "media_type": "video/mp4",
  "size_bytes": 1234567,
  "duration_ms": 45000,
  "width": 1280,
  "height": 720
}
```

Required fields: `artifact_id`, `kind`, `uri`, `sha256`, `media_type`,
`size_bytes`.

Optional fields: `duration_ms`, `width`, `height`.

`kind` is one of:

```text
source_snapshot
storyboard
hero_image
narration_audio
background_score
generated_video
release_video
audio_changelog
genblaze_manifest
manifest_candidate
signed_manifest
detached_signature
public_key
publication_marker
```

### 3.2 ProviderAttempt

```json
{
  "sequence": 1,
  "provider": "gmicloud",
  "model": "configured-model-id",
  "status": "succeeded",
  "latency_ms": 1200,
  "estimated_cost_microusd": 10000,
  "actual_cost_microusd": 9000,
  "error_class": null,
  "fallback_from": null,
  "external_job_id_hash": null
}
```

`status` is `started`, `succeeded`, `failed`, or `unknown`.
`error_class`, `fallback_from`, and `external_job_id_hash` are optional.
External job IDs are hashed before crossing a service boundary.

### 3.3 FailureData

```json
{
  "run_id": "01900000-0000-7000-8000-000000000000",
  "step_id": "01900000-0000-7000-8000-000000000001",
  "stage": "generation.image",
  "code": "PROVIDER_EXHAUSTED",
  "retryable": true,
  "attempt": 2,
  "provider": "gmicloud",
  "safe_message": "All configured image providers failed.",
  "occurred_at": "2026-07-23T10:15:30.123Z"
}
```

`provider` is optional. `safe_message` is safe for dashboard display and MUST
NOT include credentials, prompts, release body text, or a raw provider response.

Stable failure codes:

```text
INVALID_MESSAGE
INVALID_SOURCE
INVALID_STATE
UNSUPPORTED_INPUT
CLAIM_GROUNDING_FAILED
PROVIDER_AUTH_FAILED
PROVIDER_RATE_LIMITED
PROVIDER_TIMEOUT
PROVIDER_POLICY_REJECTED
PROVIDER_EXHAUSTED
BUDGET_EXCEEDED
DEADLINE_EXCEEDED
ARTIFACT_NOT_FOUND
ARTIFACT_HASH_MISMATCH
MEDIA_VALIDATION_FAILED
SIGNATURE_FAILED
UNKNOWN_SIGNING_KEY
PUBLICATION_FAILED
RETENTION_CHECK_FAILED
NOTIFICATION_FAILED
INTERNAL_ERROR
```

## 4. Run state contract

The Workflow Service is the sole writer of run state.

```text
RECEIVED
SCRIPTING
GENERATING
ASSEMBLING
PROVENANCE_PREPARING
AWAITING_APPROVAL
PROVENANCE_SIGNING
PUBLISHING
PUBLISHED
REJECTED
FAILED
CANCELLED
```

Legal forward transitions:

```text
RECEIVED -> SCRIPTING
SCRIPTING -> GENERATING
GENERATING -> ASSEMBLING
ASSEMBLING -> PROVENANCE_PREPARING
PROVENANCE_PREPARING -> AWAITING_APPROVAL
AWAITING_APPROVAL -> REJECTED
AWAITING_APPROVAL -> PROVENANCE_SIGNING
PROVENANCE_SIGNING -> PUBLISHING
PUBLISHING -> PUBLISHED
```

Any nonterminal processing state may move to `FAILED`. `RECEIVED`, `SCRIPTING`,
`GENERATING`, `ASSEMBLING`, and `AWAITING_APPROVAL` may move to `CANCELLED`.
Retry is a command that consults `failed_stage` and returns to that stage; it is
not a generic arbitrary transition.

`PUBLISHED`, `REJECTED`, and `CANCELLED` are terminal for that run.

## 5. Event types and payloads

All type strings include the `oryn.` prefix shown below.

### 5.1 Release detected

**Type:** `oryn.release.detected.v1`

Producer: Edge. Consumer: Workflow.

```json
{
  "project_id": "01900000-0000-7000-8000-000000000000",
  "delivery_id": "github-delivery-guid",
  "github_repository_id": 123456,
  "repository_full_name": "owner/repository",
  "github_release_id": 234567,
  "tag_name": "v1.2.3",
  "commit_sha": "40-lowercase-hex-git-sha",
  "release_url": "https://github.com/owner/repository/releases/tag/v1.2.3",
  "source_snapshot": {},
  "source_snapshot_uri": "b2://oryn-drafts-dev/ingress/github-delivery-guid/release.json",
  "source_snapshot_sha256": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
  "published_at": "2026-07-23T10:15:30.123Z"
}
```

`source_snapshot` contains only normalized release fields required by Workflow:
repository ID/name, release ID, tag, title, body, author login, URL,
`published_at`, resolved commit SHA, and delivery ID. It is included to avoid a
hard runtime dependency on B2 for initial run creation; the URI/hash is the
archival evidence.

### 5.2 Generation requested

Types:

```text
oryn.generation.script.requested.v1
oryn.generation.image.requested.v1
oryn.generation.voice.requested.v1
oryn.generation.score.requested.v1
oryn.generation.video.requested.v1
```

Producer: Workflow. Consumer: Generation.

```json
{
  "run_id": "01900000-0000-7000-8000-000000000000",
  "step_id": "01900000-0000-7000-8000-000000000001",
  "modality": "script",
  "idempotency_key": "run:step:input-hash:policy-v1",
  "input_hash": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
  "source_snapshot": {},
  "input_artifacts": [],
  "policy_version": "demo-v1",
  "deadline_at": "2026-07-23T10:20:30.123Z",
  "remaining_budget_microusd": 500000
}
```

`modality` is `script`, `image`, `voice`, `score`, or `video`.
`source_snapshot` is required for script and optional/empty for other
modalities. `input_artifacts` contains the storyboard for image/voice/score and
the approved hero input for stretch video.

### 5.3 Generation completed

Types:

```text
oryn.generation.script.completed.v1
oryn.generation.image.completed.v1
oryn.generation.voice.completed.v1
oryn.generation.score.completed.v1
oryn.generation.video.completed.v1
```

Producer: Generation. Consumer: Workflow.

```json
{
  "run_id": "01900000-0000-7000-8000-000000000000",
  "step_id": "01900000-0000-7000-8000-000000000001",
  "modality": "script",
  "idempotency_key": "run:step:input-hash:policy-v1",
  "input_hash": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
  "artifact": {},
  "genblaze_manifest": {},
  "provider_attempts": [],
  "actual_cost_microusd": 9000,
  "completed_at": "2026-07-23T10:16:30.123Z"
}
```

`artifact` and `genblaze_manifest` are `ArtifactRef` objects. Completion means
both object hashes were computed and the objects are readable from the draft
bucket.

### 5.4 Generation failed

Types replace `.completed.v1` above with `.failed.v1`. The payload is
`FailureData` plus the matching `idempotency_key` and `input_hash`.

### 5.5 Assembly requested

**Type:** `oryn.assembly.requested.v1`

Producer: Workflow. Consumer: Assembly.

```json
{
  "run_id": "01900000-0000-7000-8000-000000000000",
  "step_id": "01900000-0000-7000-8000-000000000020",
  "idempotency_key": "run:assembly:input-set-hash:profile-v1",
  "input_set_hash": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
  "storyboard": {},
  "hero_image": {},
  "narration_audio": {},
  "background_score": null,
  "output_profile": {
    "name": "web-720p-v1",
    "width": 1280,
    "height": 720,
    "max_duration_ms": 60000,
    "video_codec": "h264",
    "audio_codec": "aac"
  },
  "deadline_at": "2026-07-23T10:25:30.123Z"
}
```

Artifact fields are `ArtifactRef`. `background_score` is optional.

### 5.6 Assembly completed

**Type:** `oryn.assembly.completed.v1`

Producer: Assembly. Consumer: Workflow.

```json
{
  "run_id": "01900000-0000-7000-8000-000000000000",
  "step_id": "01900000-0000-7000-8000-000000000020",
  "idempotency_key": "run:assembly:input-set-hash:profile-v1",
  "input_set_hash": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
  "release_video": {},
  "audio_changelog": null,
  "ffmpeg_version": "string",
  "filter_graph_sha256": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
  "validation": {
    "valid": true,
    "duration_ms": 45000,
    "width": 1280,
    "height": 720,
    "video_codec": "h264",
    "audio_codec": "aac"
  },
  "completed_at": "2026-07-23T10:18:30.123Z"
}
```

`audio_changelog` is optional. `release_video` is an `ArtifactRef`.

### 5.7 Assembly failed

**Type:** `oryn.assembly.failed.v1`

Payload: `FailureData` plus `idempotency_key` and `input_set_hash`.

### 5.8 Provenance prepare requested

**Type:** `oryn.provenance.prepare.requested.v1`

Producer: Workflow. Consumer: Provenance.

```json
{
  "run_id": "01900000-0000-7000-8000-000000000000",
  "step_id": "01900000-0000-7000-8000-000000000030",
  "idempotency_key": "run:provenance-prepare:artifact-set-hash:schema-v1",
  "source_snapshot": {},
  "pipeline": {
    "name": "oryn",
    "version": "demo-v1",
    "source_commit": "40-lowercase-hex-git-sha"
  },
  "artifacts": [],
  "genblaze_manifests": [],
  "artifact_set_hash": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
}
```

`artifacts` and `genblaze_manifests` contain `ArtifactRef` objects.

### 5.9 Provenance prepared

**Type:** `oryn.provenance.prepared.v1`

Producer: Provenance. Consumer: Workflow.

```json
{
  "run_id": "01900000-0000-7000-8000-000000000000",
  "step_id": "01900000-0000-7000-8000-000000000030",
  "idempotency_key": "run:provenance-prepare:artifact-set-hash:schema-v1",
  "candidate_manifest": {},
  "candidate_payload_sha256": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
  "verified_artifact_count": 6,
  "prepared_at": "2026-07-23T10:19:30.123Z"
}
```

`candidate_manifest` is an `ArtifactRef` with kind `manifest_candidate`.

### 5.10 Provenance prepare failed

**Type:** `oryn.provenance.prepare.failed.v1`

Payload: `FailureData` plus `idempotency_key` and `artifact_set_hash`.

### 5.11 Run approved/rejected

Types:

```text
oryn.run.approved.v1
oryn.run.rejected.v1
```

Producer: Workflow. Consumers: audit subscribers; approval also causes Workflow
to emit a finalize command.

```json
{
  "run_id": "01900000-0000-7000-8000-000000000000",
  "decision": "approved",
  "reviewer_id": "01900000-0000-7000-8000-000000000040",
  "candidate_payload_sha256": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
  "reason": null,
  "decided_at": "2026-07-23T10:20:30.123Z"
}
```

`decision` is `approved` or `rejected`. `reason` is required for rejection and
optional for approval.

### 5.12 Provenance finalize requested

**Type:** `oryn.provenance.finalize.requested.v1`

Producer: Workflow. Consumer: Provenance.

```json
{
  "run_id": "01900000-0000-7000-8000-000000000000",
  "step_id": "01900000-0000-7000-8000-000000000031",
  "idempotency_key": "run:provenance-finalize:candidate-hash:approval-id",
  "candidate_manifest": {},
  "candidate_payload_sha256": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
  "approval": {
    "approval_id": "01900000-0000-7000-8000-000000000041",
    "decision": "approved",
    "reviewer_id": "01900000-0000-7000-8000-000000000040",
    "candidate_payload_sha256": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
    "decided_at": "2026-07-23T10:20:30.123Z"
  }
}
```

### 5.13 Provenance finalized

**Type:** `oryn.provenance.finalized.v1`

Producer: Provenance. Consumer: Workflow.

```json
{
  "run_id": "01900000-0000-7000-8000-000000000000",
  "step_id": "01900000-0000-7000-8000-000000000031",
  "idempotency_key": "run:provenance-finalize:candidate-hash:approval-id",
  "manifest_id": "01900000-0000-7000-8000-000000000050",
  "signed_manifest": {},
  "detached_signature": {},
  "final_payload_sha256": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
  "key_id": "oryn-demo-2026-01",
  "signature_algorithm": "Ed25519",
  "finalized_at": "2026-07-23T10:21:30.123Z"
}
```

The two artifact fields are `ArtifactRef` objects.

### 5.14 Provenance finalize failed

**Type:** `oryn.provenance.finalize.failed.v1`

Payload: `FailureData` plus `idempotency_key` and
`candidate_payload_sha256`.

### 5.15 Publication requested

**Type:** `oryn.publication.requested.v1`

Producer: Workflow. Consumer: Delivery.

```json
{
  "run_id": "01900000-0000-7000-8000-000000000000",
  "publication_id": "01900000-0000-7000-8000-000000000060",
  "idempotency_key": "run:publication:manifest-hash:destination-v1",
  "project_id": "01900000-0000-7000-8000-000000000000",
  "tag_name": "v1.2.3",
  "signed_manifest": {},
  "detached_signature": {},
  "artifacts": [],
  "retention": {
    "mode": "compliance",
    "retain_until": "2026-07-24T10:21:30.123Z"
  }
}
```

Artifact fields are `ArtifactRef`. `retention.mode` is `governance` or
`compliance`.

### 5.16 Publication completed

**Type:** `oryn.publication.completed.v1`

Producer: Delivery. Consumer: Workflow.

```json
{
  "run_id": "01900000-0000-7000-8000-000000000000",
  "publication_id": "01900000-0000-7000-8000-000000000060",
  "idempotency_key": "run:publication:manifest-hash:destination-v1",
  "published_prefix": "b2://oryn-published-dev/projects/0190/releases/v1.2.3/0190/",
  "published_objects": [],
  "publication_marker": {},
  "retention": {
    "mode": "compliance",
    "retain_until": "2026-07-24T10:21:30.123Z",
    "verified": true
  },
  "completed_at": "2026-07-23T10:22:30.123Z"
}
```

`published_objects` and `publication_marker` use `ArtifactRef`.

### 5.17 Publication failed

**Type:** `oryn.publication.failed.v1`

Payload: `FailureData` plus `publication_id` and `idempotency_key`.

### 5.18 Notification completed

**Type:** `oryn.notification.completed.v1`

Producer: Delivery. Consumer: Workflow/observability.

```json
{
  "run_id": "01900000-0000-7000-8000-000000000000",
  "publication_id": "01900000-0000-7000-8000-000000000060",
  "channel": "slack",
  "destination_hash": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
  "delivery_attempt": 1,
  "completed_at": "2026-07-23T10:23:30.123Z"
}
```

## 6. RabbitMQ topology

Exchanges:

```text
oryn.events                 topic, durable
oryn.commands               direct, durable
oryn.dlx                    topic, durable
```

Command queues and routing keys:

| Queue | Routing key | Owner |
|---|---|---|
| `oryn.commands.generation.script` | `generation.script` | Plan 2 |
| `oryn.commands.generation.image` | `generation.image` | Plan 2 |
| `oryn.commands.generation.voice` | `generation.voice` | Plan 2 |
| `oryn.commands.generation.score` | `generation.score` | Plan 2 |
| `oryn.commands.generation.video` | `generation.video` | Plan 2 |
| `oryn.commands.assembly` | `assembly` | Plan 2 |
| `oryn.commands.provenance.prepare` | `provenance.prepare` | Plan 3 |
| `oryn.commands.provenance.finalize` | `provenance.finalize` | Plan 3 |
| `oryn.commands.delivery.publish` | `delivery.publish` | Plan 3 |

Result events are published to `oryn.events` with routing key equal to the full
event `type`. Workflow owns queues bound to the result event types it consumes.

All queues:

- are durable;
- use manual acknowledgements;
- dead-letter to `oryn.dlx`;
- use publisher confirms;
- have a workstream-owned DLQ;
- use prefetch 1 for image, video, and assembly;
- never requeue immediately in a tight loop.

## 7. Public HTTP contract

The Edge Service owns `/v1/**`. The dashboard never calls Workflow directly.

### 7.1 Error response

All non-2xx application errors use:

```json
{
  "type": "https://oryn.dev/problems/invalid-state",
  "title": "Invalid run state",
  "status": 409,
  "code": "INVALID_STATE",
  "detail": "The run is not awaiting approval.",
  "request_id": "01J00000000000000000000000"
}
```

### 7.2 RunView

```json
{
  "id": "01900000-0000-7000-8000-000000000000",
  "project_id": "01900000-0000-7000-8000-000000000000",
  "repository_full_name": "owner/repository",
  "github_release_id": 234567,
  "tag_name": "v1.2.3",
  "commit_sha": "40-lowercase-hex-git-sha",
  "state": "AWAITING_APPROVAL",
  "state_version": 7,
  "policy_version": "demo-v1",
  "progress": {
    "completed_steps": 5,
    "total_steps": 7
  },
  "steps": [],
  "artifacts": [],
  "candidate_manifest": null,
  "candidate_payload_sha256": null,
  "final_manifest": null,
  "approval": null,
  "failure": null,
  "estimated_cost_microusd": 100000,
  "actual_cost_microusd": 90000,
  "created_at": "2026-07-23T10:15:30.123Z",
  "updated_at": "2026-07-23T10:19:30.123Z"
}
```

`steps` include `id`, `step_type`, `state`, `attempt_count`, `provider`,
`model`, `started_at`, `finished_at`, and optional `error_code`.
`artifacts` use `ArtifactRef`.

### 7.3 Endpoints

| Method | Path | Input | Success |
|---|---|---|---|
| `POST` | `/webhooks/github` | Raw GitHub body and headers | `202` |
| `GET` | `/auth/github/login` | — | `302` |
| `GET` | `/auth/github/callback` | OAuth query | `302` |
| `POST` | `/auth/logout` | CSRF-protected session | `204` |
| `GET` | `/v1/projects` | Pagination | `200` list |
| `POST` | `/v1/projects` | Repository/installation identifiers | `201` |
| `GET` | `/v1/runs` | `project_id`, `state`, `tag`, `cursor`, `limit` | `200` cursor page |
| `GET` | `/v1/runs/{run_id}` | — | `200 RunView` |
| `POST` | `/v1/runs/{run_id}/approve` | ApprovalRequest | `202 RunView` |
| `POST` | `/v1/runs/{run_id}/reject` | RejectionRequest | `202 RunView` |
| `POST` | `/v1/runs/{run_id}/retry` | RetryRequest | `202 RunView` |
| `POST` | `/v1/runs/{run_id}/cancel` | StateVersionRequest | `202 RunView` |
| `GET` | `/v1/runs/{run_id}/artifacts` | — | `200 ArtifactRef[]` |
| `POST` | `/v1/runs/{run_id}/verify` | `StateVersionRequest` | `202 VerificationView` |
| `GET` | `/v1/artifacts/{artifact_id}/download-url` | — | `200` short-lived URL |
| `GET` | `/v1/public-keys/{key_id}` | — | `200` PEM |
| `GET` | `/health/live` | — | `200` |
| `GET` | `/health/ready` | — | `200` or `503` |

State-changing requests require an `Idempotency-Key` header.

```json
{
  "state_version": 7,
  "candidate_payload_sha256": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
}
```

`ApprovalRequest` is the shape above.

`RejectionRequest` adds required `reason` with length 1–1000.

`RetryRequest` contains `state_version` and optional `failed_stage`; the server
validates it against the stored failure.

`StateVersionRequest` contains only `state_version`.

The server returns `409 INVALID_STATE` or `409 STATE_VERSION_CONFLICT` for stale
decisions. It returns `422` for invalid input and `401/403` for authentication
or authorization failures.

### 7.4 Authentication

- Reviewer authentication uses GitHub OAuth and an HTTP-only, Secure,
  SameSite=Lax session cookie.
- State-changing browser requests require CSRF protection.
- The MVP reviewer is allowlisted by GitHub login or user ID.
- The dashboard receives no GitHub App private key, provider key, B2 key, Slack
  URL, or Ed25519 private key.

### 7.5 Delivery webhook

`POST /webhooks/b2` is exposed by Delivery, not Edge. It accepts only Backblaze
B2 Event Notification JSON over HTTPS, validates
`X-Bz-Event-Notification-Signature` over the raw bytes, persists unseen event
IDs, and returns `200` before Slack work. It is not called by the dashboard and
does not use reviewer sessions.

## 8. B2 object contract

Draft objects:

```text
runs/<run_id>/source/release.json
runs/<run_id>/storyboard/storyboard.json
runs/<run_id>/image/hero.png
runs/<run_id>/audio/narration.mp3
runs/<run_id>/audio/score.mp3
runs/<run_id>/assembly/release.mp4
runs/<run_id>/genblaze/<step_id>/manifest.json
runs/<run_id>/provenance/manifest.candidate.json
runs/<run_id>/provenance/manifest.json
runs/<run_id>/provenance/manifest.sig
```

Published objects:

```text
projects/<project_id>/releases/<tag>/<publication_id>/release.mp4
projects/<project_id>/releases/<tag>/<publication_id>/hero.png
projects/<project_id>/releases/<tag>/<publication_id>/narration.mp3
projects/<project_id>/releases/<tag>/<publication_id>/manifest.json
projects/<project_id>/releases/<tag>/<publication_id>/manifest.sig
projects/<project_id>/releases/<tag>/<publication_id>/public-key.pem
_events/<publication_id>.json
```

The Delivery Service uploads/verifies package objects first and writes the
`_events/<publication_id>.json` marker last. The B2 notification rule watches
only `_events/`. Published keys are never overwritten.

## 9. Compatibility rules

- Adding an optional field is backward-compatible only after all consumers
  tolerate it and the strict schema is updated in a dedicated contract PR.
- Renaming/removing a field, changing meaning, or adding a required field
  requires a `.v2` type/schema.
- Producers deploy after compatible consumers.
- A feature branch may not independently bump a contract version.
- Database schemas are private implementation details and are never used as
  integration contracts.
- Prompt/model/provider policy files are service configuration, not shared
  contracts.
