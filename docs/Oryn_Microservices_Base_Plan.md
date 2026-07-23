# Oryn — Microservices Base Plan

**Status:** Implementation baseline

**Last updated:** 2026-07-23

**Source idea:** [Oryn_Final_Plan.md](./Oryn_Final_Plan.md)

**Primary constraint:** Three-week hackathon, two to three builders

## 1. Executive summary

Oryn converts a GitHub release into a short narrated release video, hero image,
and optional audio clip. It records the release source, model/provider inputs,
generation parameters, output hashes, and approval in a canonical manifest. The
manifest is signed with Ed25519, and approved assets are stored under Backblaze
B2 Object Lock. Nothing is published without a human approval.

This plan uses a deliberately small microservices architecture:

1. **Edge Service** — GitHub ingress, user authentication, public API, and
   dashboard backend-for-frontend.
2. **Workflow Service** — run state machine, fan-out/fan-in orchestration,
   approval, retry, and cost/time budgets.
3. **Generation Service** — storyboard, image, voice, score, and optional video
   generation through Genblaze provider adapters.
4. **Assembly Service** — deterministic FFmpeg composition and media
   validation.
5. **Provenance Service** — canonical manifest construction, Ed25519 signing,
   and verification.
6. **Delivery Service** — immutable B2 publication, B2 event consumption,
   Slack/changelog delivery, and notification deduplication.

The services are independently deployable but live in one monorepo. They share
one PostgreSQL cluster and one RabbitMQ cluster for the MVP, while owning
separate schemas, credentials, queues, and data. B2 owns large artifacts; the
database stores only metadata and object references.

The implementation order is a walking skeleton first: one hard-coded release
travels through all six services using fake providers, then real Genblaze
adapters replace the fakes one modality at a time.

The branch-safe three-person execution package is in
[`plan/README.md`](../plan/README.md), with individual
[`plan-1`](../plan/plan-1.md), [`plan-2`](../plan/plan-2.md), and
[`plan-3`](../plan/plan-3.md) workstreams.

## 2. Product definition

### 2.1 Problem

Most releases never receive watchable media because creating a script, artwork,
voice-over, score, and video is slow and expensive. AI can automate the work,
but it also creates a trust problem: viewers and legal/DevRel teams need to know
which release and commit a claim came from, which systems produced the asset,
and whether it changed after approval.

### 2.2 Product promise

> Tag a release, receive a grounded media package for review, approve it, and
> publish an immutable, cryptographically verifiable record of what was made.

### 2.3 Primary users

| User | Need |
|---|---|
| Developer/maintainer | Trigger media generation from a normal release flow |
| DevRel/marketing reviewer | Preview, verify, approve, or reject the package |
| Legal/compliance reviewer | Trace every claim and asset to source and producer |
| Audience | Watch or listen to an accessible release recap |
| Operator | Diagnose provider failures, retries, cost, and delivery status |

### 2.4 MVP outputs

- One 30–60 second, 1280×720 H.264/AAC MP4 using pan/zoom motion.
- One hero image.
- One narration track.
- One machine-readable storyboard with claim-to-source references.
- One signed Oryn manifest plus the Genblaze manifest.
- One Slack message after immutable publication.
- Optional audio-only changelog clip if the core path is stable.

### 2.5 Non-goals for the hackathon

- A full video editor or content management system.
- Automatic publishing without approval.
- General-purpose CI/CD orchestration.
- Event sourcing or CQRS.
- Per-service database servers.
- Kubernetes.
- Multi-region active-active deployment.
- Guaranteed deterministic regeneration from nondeterministic external models.
- Full enterprise tenancy, billing, or fine-grained organization RBAC.

## 3. Constraints and assumptions

### 3.1 Known constraints

- Team: two to three people.
- Timeline: three weeks.
- Media APIs are slow, costly, quota-limited, and sometimes asynchronous.
- GitHub and B2 webhooks must acknowledge quickly and process asynchronously.
- The final demo must show provider failover, verification, approval,
  publication, notification, and failed deletion under Object Lock.
- True text-to-video is a stretch feature; deterministic pan/zoom is the MVP.

### 3.2 Planning assumptions

These are explicit defaults, not facts from the source document:

- Initial load is below 100 repositories and 20 concurrent runs.
- A release produces no more than 10 intermediate media objects and 500 MB of
  temporary data.
- One region is sufficient for the hackathon.
- Eventual consistency of a few seconds between services and the dashboard is
  acceptable.
- A run may be replayed, but a published version is never overwritten; a
  corrected release creates a new publication version.
- The demo environment has one admin/reviewer allowlist.

Revisit service sizing and isolation after measuring real run volume and team
growth. The boundaries below are justified by different workload profiles:
low-latency ingress, long-lived API generation, CPU-heavy assembly, restricted
signing, and external delivery.

## 4. Success criteria

### 4.1 Product acceptance

- A GitHub `release` webhook with `action=published` creates exactly one run for
  a delivery.
- The source tag is resolved to an exact commit SHA before generation.
- Every script claim refers to a release-note source span.
- Image, voice, and optional score generate in parallel after script approval by
  machine validation.
- A primary provider can be forced to fail and the configured fallback succeeds.
- The final MP4 is playable and passes `ffprobe` validation.
- A reviewer can approve or reject only a run in `AWAITING_APPROVAL`.
- Rejected media is never copied into the published bucket.
- Approval produces a canonical signed manifest and immutable B2 objects.
- Local verification detects both a modified asset and a modified manifest.
- A B2 object-created event produces one Slack notification even when delivered
  more than once.

### 4.2 Initial service objectives

| Concern | MVP target |
|---|---|
| GitHub webhook acknowledgement | p95 under 2 seconds; always under 10 seconds |
| B2 webhook acknowledgement | under 3 seconds |
| Duplicate processing | Zero duplicate runs/publications for a repeated event ID |
| Queue durability | No accepted command lost on a normal service restart |
| Dashboard status freshness | Within 3 seconds of committed run state |
| Pan/zoom package completion | Under 10 minutes excluding prolonged provider outage |
| Approval protection | 100% of publications have an approval audit record |
| Verification | 100% of published objects match the signed manifest |
| Cost control | Configurable per-run ceiling; stop before dispatching over-budget work |

These are engineering targets for the demo, not a public availability SLA.

## 5. Architecture principles

1. **Each service owns a bounded capability and its data.**
2. **Large binaries go directly to B2; RabbitMQ carries references, not media.**
3. **Webhook endpoints validate, persist, enqueue, and return quickly.**
4. **Delivery is at least once; all consumers and commands are idempotent.**
5. **The Workflow Service is the single authority for run state.**
6. **A local transaction writes both domain state and an outbox record.**
7. **No service reads or writes another service's schema.**
8. **Provider SDK details stay behind Generation Service adapters.**
9. **Publication is append-only and human-gated.**
10. **The simplest media path is the default; true video generation is optional.**

## 6. System context

```mermaid
flowchart LR
    GH[GitHub Releases] -->|signed webhook| EDGE[Edge Service]
    USER[Reviewer] --> UI[Next.js Dashboard]
    UI -->|HTTPS/JSON| EDGE

    EDGE --> MQ[(RabbitMQ)]
    MQ <--> WF[Workflow Service]
    MQ <--> GEN[Generation Service]
    MQ <--> ASM[Assembly Service]
    MQ <--> PROV[Provenance Service]
    MQ <--> DEL[Delivery Service]

    EDGE --> PG[(PostgreSQL)]
    WF --> PG
    GEN --> PG
    ASM --> PG
    PROV --> PG
    DEL --> PG

    GEN <--> AI[Genblaze Providers]
    GEN --> DRAFT[(B2 Draft Bucket)]
    ASM <--> DRAFT
    PROV <--> DRAFT
    DEL <--> DRAFT
    DEL --> PUB[(B2 Published Bucket<br/>Object Lock)]
    PUB -->|signed event webhook| DEL
    DEL --> SLACK[Slack]
    DEL --> CHANGELOG[Changelog Adapter]
```

### 6.1 Why these boundaries

| Service | Independent reason to exist |
|---|---|
| Edge | Internet-facing trust boundary and low-latency webhook/API workload |
| Workflow | Central lifecycle consistency without distributing a state machine |
| Generation | Provider-specific quotas, high latency, and scale by modality |
| Assembly | CPU, memory, FFmpeg, and temporary disk differ from API workloads |
| Provenance | Signing key access is a narrow security boundary |
| Delivery | Storage permissions and outbound notification retries are isolated |

Do not split generation into separate image/audio/video codebases during the
hackathon. Use one deployable service with separate queues and worker profiles.
That preserves independent scaling without multiplying maintenance.

## 7. Service catalog

### 7.1 Edge Service

**Responsibilities**

- Receive GitHub `release` webhooks and allow only `action=published`.
- Preserve the raw body and validate `X-Hub-Signature-256` before parsing.
- Deduplicate with `X-GitHub-Delivery`.
- Resolve the Git tag/ref to an immutable commit SHA through the GitHub App API.
- Capture a normalized release snapshot and its SHA-256 digest.
- Manage demo projects, GitHub App installations, reviewer sessions, and
  allowlisted roles.
- Expose the public REST API used by the dashboard.
- Translate public API calls into authenticated workflow commands.
- Return short-lived, read-only B2 presigned URLs for previews.

**Does not**

- Run media jobs.
- Decide run-state transitions.
- Sign or publish assets.

**Owned data**

- `projects`
- `github_installations`
- `webhook_deliveries`
- `users`
- `sessions`
- `outbox_events`

### 7.2 Workflow Service

**Responsibilities**

- Own the run and step state machine.
- Create a run from a verified release snapshot.
- Dispatch generation commands and aggregate parallel results.
- Apply retry, fallback, deadline, cancellation, and cost policies.
- Dispatch assembly and provenance-preparation commands when prerequisites are
  complete.
- Accept approval/rejection commands with optimistic concurrency.
- After approval, dispatch final manifest signing and then publication.
- Project run status to the dashboard API.

**Does not**

- Call model providers directly.
- Handle media binaries.
- Hold the Ed25519 private key.

**Owned data**

- `runs`
- `run_steps`
- `approvals`
- `run_failures`
- `inbox_messages`
- `outbox_events`

### 7.3 Generation Service

**Responsibilities**

- Validate structured generation requests.
- Execute Genblaze pipelines and modality-specific provider fallback chains.
- Generate the storyboard, hero image, narration, score, and optional video.
- Enforce prompt/input size and per-provider deadlines.
- Persist intermediate assets and Genblaze manifests to the draft bucket.
- Emit normalized results containing hashes, dimensions/duration, provider,
  model, parameters, attempts, and object references.
- Reuse development outputs with StepCache or an equivalent cache adapter.

**Worker profiles**

- `script`
- `image`
- `voice`
- `score`
- `video-stretch`

**Owned data**

- `generation_attempts`
- `provider_attempts`
- `cache_entries` metadata
- `inbox_messages`
- `outbox_events`

### 7.4 Assembly Service

**Responsibilities**

- Download approved generation inputs from the draft bucket.
- Create a deterministic FFmpeg filter graph.
- Add pan/zoom, narration, mixed score, captions, and metadata.
- Limit loudness and validate codec, size, duration, stream count, and
  decodability with `ffprobe`.
- Upload the final draft MP4 and audio clip to the draft bucket.
- Remove run-scoped temporary files after success or failure.

**Owned data**

- `assembly_attempts`
- `media_validations`
- `inbox_messages`
- `outbox_events`

### 7.5 Provenance Service

**Responsibilities**

- Fetch and validate the Oryn inputs and Genblaze manifest.
- Build and hash a candidate manifest for reviewer inspection.
- Hash all referenced assets with SHA-256.
- After approval, confirm that the approved candidate hash still matches, add
  the approval record, and canonicalize the final payload with JSON
  Canonicalization Scheme semantics.
- Sign the final canonical payload bytes with Ed25519.
- Store the candidate, final manifest envelope, detached signature, and public
  key reference in the draft bucket.
- Verify local/draft/published assets on request.
- Support key IDs so key rotation does not invalidate old publications.

**Owned data**

- `manifests`
- `signing_keys` public metadata only
- `verification_attempts`
- `inbox_messages`
- `outbox_events`

The private signing key exists only in the service's secret store/memory. It is
never stored in PostgreSQL, B2, logs, or the repository.

### 7.6 Delivery Service

**Responsibilities**

- Re-verify the approved manifest and asset hashes before publication.
- Copy/upload the final package from the draft bucket into the immutable
  published bucket using versioned object names.
- Apply/check Object Lock retention.
- Write a publication-complete marker only after all package objects have been
  uploaded and verified.
- Receive Backblaze B2 Event Notifications.
- Validate the B2 HMAC-SHA256 notification signature against the raw body.
- Deduplicate B2 `eventId` values and acknowledge before slow delivery work.
- Post Slack messages and update the changelog adapter.
- Retry outbound notifications without repeating a publication.

**Owned data**

- `publications`
- `b2_events`
- `delivery_attempts`
- `inbox_messages`
- `outbox_events`

## 8. Core workflows

### 8.1 Release-to-review

```mermaid
sequenceDiagram
    participant G as GitHub
    participant E as Edge
    participant Q as RabbitMQ
    participant W as Workflow
    participant N as Generation
    participant A as Assembly
    participant P as Provenance
    participant B as B2 Draft

    G->>E: release event, action=published + HMAC
    E->>E: Verify, dedupe, resolve commit
    E->>Q: release.detected.v1
    E-->>G: 202 Accepted
    Q->>W: release.detected.v1
    W->>Q: generation.script.requested.v1
    Q->>N: Script command
    N->>B: storyboard.json + Genblaze manifest
    N->>Q: generation.script.completed.v1
    Q->>W: result
    W->>Q: image, voice, score commands
    par Image
        Q->>N: Generate image
    and Voice
        Q->>N: Generate narration
    and Score
        Q->>N: Generate optional score
    end
    N->>B: Draft artifacts
    N->>Q: generation.completed.v1
    Q->>W: All results
    W->>Q: assembly.requested.v1
    Q->>A: Assembly command
    A->>B: final-draft.mp4
    A->>Q: assembly.completed.v1
    Q->>W: result
    W->>Q: provenance.prepare.requested.v1
    Q->>P: Prepare/verify candidate
    P->>B: manifest.candidate.json
    P->>Q: provenance.prepared.v1
    Q->>W: result
    W->>W: AWAITING_APPROVAL
```

### 8.2 Approval-to-delivery

```mermaid
sequenceDiagram
    participant U as Reviewer
    participant UI as Dashboard
    participant E as Edge
    participant W as Workflow
    participant Q as RabbitMQ
    participant P as Provenance
    participant D as Delivery
    participant PB as B2 Published
    participant S as Slack

    U->>UI: Approve run
    UI->>E: POST /v1/runs/{id}/approve
    E->>W: Authenticated approval command
    W->>W: Record approver + candidate hash + state version
    W->>Q: provenance.finalize.requested.v1
    Q->>P: Add approval, canonicalize, sign
    P->>Q: provenance.finalized.v1
    Q->>W: Final signed manifest
    W->>Q: publication.requested.v1
    Q->>D: Publish command
    D->>D: Reverify signature and hashes
    D->>PB: Upload immutable package
    D->>PB: Upload _events/{publication_id}.json last
    PB-->>D: Marker object-created webhook
    D-->>PB: 200 OK after validate + persist
    D->>Q: publication.completed.v1
    Q->>W: Mark PUBLISHED
    D->>S: Release media message
```

### 8.3 Run state machine

```mermaid
stateDiagram-v2
    [*] --> RECEIVED
    RECEIVED --> SCRIPTING
    SCRIPTING --> GENERATING
    GENERATING --> ASSEMBLING
    ASSEMBLING --> PROVENANCE_PREPARING
    PROVENANCE_PREPARING --> AWAITING_APPROVAL
    AWAITING_APPROVAL --> REJECTED
    AWAITING_APPROVAL --> PROVENANCE_SIGNING
    PROVENANCE_SIGNING --> PUBLISHING
    PUBLISHING --> PUBLISHED

    SCRIPTING --> FAILED
    GENERATING --> FAILED
    ASSEMBLING --> FAILED
    PROVENANCE_PREPARING --> FAILED
    PROVENANCE_SIGNING --> FAILED
    PUBLISHING --> FAILED

    FAILED --> SCRIPTING: retry script
    FAILED --> GENERATING: retry media
    FAILED --> ASSEMBLING: retry assembly
    FAILED --> PROVENANCE_PREPARING: retry preparation
    FAILED --> PROVENANCE_SIGNING: retry signing
    FAILED --> PUBLISHING: retry delivery

    RECEIVED --> CANCELLED
    SCRIPTING --> CANCELLED
    GENERATING --> CANCELLED
    ASSEMBLING --> CANCELLED
    AWAITING_APPROVAL --> CANCELLED
```

The Workflow Service records the failed stage so a retry returns to a legal
state. `PUBLISHED` is terminal. A correction creates a new run/publication.

## 9. API baseline

The Edge Service publishes OpenAPI 3.1 and generates a TypeScript client for the
dashboard. JSON fields use `snake_case` on the wire to match Python contracts.

### 9.1 Public endpoints

| Method | Endpoint | Purpose |
|---|---|---|
| `POST` | `/webhooks/github` | Receive and validate GitHub releases |
| `GET` | `/auth/github/login` | Begin reviewer login |
| `GET` | `/auth/github/callback` | Complete reviewer login |
| `POST` | `/auth/logout` | End reviewer session |
| `GET` | `/v1/projects` | List configured repositories |
| `POST` | `/v1/projects` | Register a GitHub App installation/repository |
| `GET` | `/v1/runs` | Filter runs by project, state, tag, or date |
| `GET` | `/v1/runs/{run_id}` | Run, steps, attempts, cost, and audit details |
| `POST` | `/v1/runs/{run_id}/approve` | Approve an awaiting run |
| `POST` | `/v1/runs/{run_id}/reject` | Reject with a reason |
| `POST` | `/v1/runs/{run_id}/retry` | Retry a failed stage |
| `POST` | `/v1/runs/{run_id}/cancel` | Cancel a nonterminal run |
| `GET` | `/v1/runs/{run_id}/artifacts` | List artifacts and verification state |
| `POST` | `/v1/runs/{run_id}/verify` | Re-run signature and hash verification |
| `GET` | `/v1/artifacts/{artifact_id}/download-url` | Short-lived private download URL |
| `GET` | `/v1/public-keys/{key_id}` | Fetch a verification public key |
| `GET` | `/health/live` | Process liveness |
| `GET` | `/health/ready` | Dependency readiness |

State-changing endpoints require `Idempotency-Key`. Responses include
`request_id`, `run_id`, and the current `state_version`.

### 9.2 Service-to-service APIs

RabbitMQ is the default internal transport. Synchronous internal HTTP is limited
to reads that cannot advance a workflow, such as the Edge Service requesting a
run projection. Every internal HTTP request has a short timeout and carries
`traceparent`, `x-request-id`, and service authentication.

## 10. Message contracts

### 10.1 Envelope

Use a CloudEvents-like JSON envelope in `packages/contracts`. Do not serialize
framework objects or database rows.

```json
{
  "specversion": "1.0",
  "id": "01J...ULID",
  "type": "oryn.generation.image.completed.v1",
  "source": "generation-service",
  "subject": "run/0190...",
  "time": "2026-07-23T10:15:30.123Z",
  "datacontenttype": "application/json",
  "correlation_id": "0190...",
  "causation_id": "01J...",
  "traceparent": "00-...",
  "attempt": 1,
  "data": {}
}
```

### 10.2 Commands and events

| Contract | Producer | Consumer |
|---|---|---|
| `release.detected.v1` | Edge | Workflow |
| `generation.script.requested.v1` | Workflow | Generation |
| `generation.image.requested.v1` | Workflow | Generation |
| `generation.voice.requested.v1` | Workflow | Generation |
| `generation.score.requested.v1` | Workflow | Generation |
| `generation.video.requested.v1` | Workflow | Generation stretch worker |
| `generation.*.completed.v1` | Generation | Workflow |
| `generation.*.failed.v1` | Generation | Workflow |
| `assembly.requested.v1` | Workflow | Assembly |
| `assembly.completed.v1` | Assembly | Workflow |
| `assembly.failed.v1` | Assembly | Workflow |
| `provenance.prepare.requested.v1` | Workflow | Provenance |
| `provenance.prepared.v1` | Provenance | Workflow |
| `provenance.prepare.failed.v1` | Provenance | Workflow |
| `provenance.finalize.requested.v1` | Workflow | Provenance |
| `provenance.finalized.v1` | Provenance | Workflow |
| `provenance.finalize.failed.v1` | Provenance | Workflow |
| `run.approved.v1` | Workflow | Audit/subscribers |
| `run.rejected.v1` | Workflow | Audit/subscribers |
| `publication.requested.v1` | Workflow | Delivery |
| `publication.completed.v1` | Delivery | Workflow |
| `publication.failed.v1` | Delivery | Workflow |
| `notification.completed.v1` | Delivery | Workflow/observability |

### 10.3 Delivery semantics

- Durable topic exchange: `oryn.events`.
- Durable direct command queues: `oryn.commands.<service>.<modality>`.
- Publisher confirms enabled.
- Manual acknowledgement after the consumer's database commit.
- Per-service dead-letter exchange and queue.
- Prefetch `1` for expensive image/video/assembly workers; tune after measuring.
- Exponential delayed retry with jitter; never immediate infinite requeue.
- Consumer inbox table has a unique `message_id`.
- Command idempotency key is stable across retries:
  `run_id:step_type:input_hash:policy_version`.
- State and outbox event are inserted in one PostgreSQL transaction.
- An outbox relay publishes and records broker confirmation.

## 11. Data architecture

### 11.1 Database strategy

Use one managed PostgreSQL cluster for the MVP with separate schemas and roles:

```text
oryn_edge
oryn_workflow
oryn_generation
oryn_assembly
oryn_provenance
oryn_delivery
```

Each service credential can access only its schema. There are no cross-schema
foreign keys or joins. Cross-service identifiers are UUIDv7/ULID values copied
into contracts. This keeps deployment affordable while preserving ownership and
an extraction path to separate database servers.

### 11.2 Core tables

**Edge**

```text
projects(
  id, github_repository_id, repository_full_name, github_installation_id,
  default_branch, active, created_at, updated_at
)
webhook_deliveries(
  delivery_id PK, event_name, action, body_sha256, status,
  received_at, processed_at, rejection_code
)
users(id, github_user_id, login, role, active, created_at)
sessions(id, user_id, token_hash, expires_at, revoked_at)
```

**Workflow**

```text
runs(
  id, project_id, github_release_id, tag_name, commit_sha,
  source_snapshot_sha256, state, failed_stage, state_version,
  policy_version, estimated_cost_usd, actual_cost_usd,
  deadline_at, created_at, updated_at, published_at
)
run_steps(
  id, run_id, step_type, state, input_hash, output_artifact_id,
  attempt_count, provider, model, started_at, finished_at, error_code
)
approvals(
  id, run_id, decision, reviewer_id, reason, candidate_payload_sha256,
  decided_at, idempotency_key
)
```

**Generation**

```text
generation_attempts(
  id, idempotency_key UNIQUE, run_id, modality, input_hash,
  policy_version, status, result_uri, result_sha256, created_at, finished_at
)
provider_attempts(
  id, generation_attempt_id, sequence, provider, model, parameters_json,
  prompt_sha256, status, external_job_id, estimated_cost_usd,
  actual_cost_usd, latency_ms, error_class
)
```

**Assembly**

```text
assembly_attempts(
  id, idempotency_key UNIQUE, run_id, input_set_hash, ffmpeg_version,
  filter_graph_sha256, status, output_uri, output_sha256, created_at, finished_at
)
media_validations(
  id, assembly_attempt_id, ffprobe_json, valid, violations_json, checked_at
)
```

**Provenance**

```text
manifests(
  id, run_id, schema_version, candidate_payload_sha256, final_payload_sha256,
  signature_base64, key_id, candidate_uri, manifest_uri, signature_uri,
  status, prepared_at, signed_at
)
verification_attempts(
  id, manifest_id, target_uri, signature_valid, asset_hashes_valid,
  result_json, verified_at
)
```

**Delivery**

```text
publications(
  id, idempotency_key UNIQUE, run_id, manifest_id, object_prefix,
  retention_mode, retain_until, status, created_at, completed_at
)
b2_events(
  event_id PK, event_type, object_name, object_version_id,
  payload_sha256, received_at, processed_at
)
delivery_attempts(
  id, publication_id, channel, destination_hash, attempt,
  status, response_code, error_class, next_attempt_at
)
```

Every schema also contains `inbox_messages` and/or `outbox_events` as needed.
Payload fields that may contain secrets are never stored.

### 11.3 B2 bucket layout

Use two private buckets, not one:

```text
oryn-drafts-<env>/
  runs/<run_id>/
    source/release.json
    storyboard/storyboard.json
    image/hero.png
    audio/narration.mp3
    audio/score.mp3
    assembly/release.mp4
    genblaze/<step_id>/manifest.json
    provenance/manifest.candidate.json
    provenance/manifest.json
    provenance/manifest.sig

oryn-published-<env>/
  projects/<project_id>/releases/<tag>/<publication_id>/
    release.mp4
    hero.png
    narration.mp3
    manifest.json
    manifest.sig
    public-key.pem
  _events/<publication_id>.json
```

Policies:

- Draft bucket: private, server-side encryption, lifecycle expiration for
  intermediates/rejected runs, no default Object Lock.
- Published bucket: private, versioned object names, Object Lock enabled,
  compliance retention for the demo, and B2 Event Notifications on the
  `_events/` prefix.
- Start with the minimum practical compliance period in a dedicated demo
  bucket. Object Lock cannot be disabled after it is enabled, and compliance
  retention cannot be shortened.
- The application never overwrites a published key.
- Delivery uploads the package first, verifies every object, commits its
  publication record, and writes `_events/<publication_id>.json` last. The B2
  event therefore represents a complete package rather than the first file in
  a multi-object upload.
- The dashboard receives short-lived presigned GET URLs; B2 keys never reach
  the browser.

This split prevents draft lifecycle rules and published immutability from
working against each other.

## 12. Provenance and claim grounding

### 12.1 Source capture

Before generation, resolve and store:

- GitHub repository ID and full name.
- Release ID, tag, URL, title, author, and publication timestamp.
- Exact tag commit SHA. Resolve `refs/tags/<tag>` and dereference annotated tag
  objects until the target is a commit; do not treat `target_commitish` as
  immutable proof.
- Release body and SHA-256 of the normalized release snapshot.
- Ingress delivery ID and verified receipt time.
- Oryn pipeline source commit and policy version.

If the tag cannot be resolved to a commit SHA, fail before spending on media.

### 12.2 Storyboard schema

The script model must return structured JSON validated with Pydantic:

```json
{
  "title": "Release title",
  "summary": "One-sentence summary",
  "scenes": [
    {
      "scene_id": "scene-01",
      "duration_seconds": 8,
      "narration": "The release adds ...",
      "visual_prompt": "A product-focused visual ...",
      "claims": [
        {
          "claim": "The release adds ...",
          "source_path": "release.body",
          "source_quote_sha256": "sha256...",
          "source_start": 120,
          "source_end": 178
        }
      ]
    }
  ]
}
```

Machine validation rejects a scene when:

- a claim has no source reference;
- a referenced span is outside the release snapshot;
- the span hash does not match;
- duration, scene count, or prompt length exceeds policy;
- the narration includes URLs, secrets, or unsupported version claims.

This is grounding evidence, not a guarantee of semantic truth. Human approval
remains mandatory.

### 12.3 Signed manifest

Before approval, Provenance writes an unsigned `manifest.candidate.json` and
computes `candidate_payload_sha256`. The dashboard shows that exact candidate,
and the approval record binds the reviewer's decision to its hash. Provenance
then creates the final payload by adding the approval record. If any candidate
field or artifact hash changed after review, finalization fails and returns the
run to review.

Use this final signed envelope:

```json
{
  "payload": {
    "schema_version": "oryn.manifest.v1",
    "manifest_id": "0190...",
    "run_id": "0190...",
    "source": {},
    "pipeline": {},
    "steps": [],
    "artifacts": [],
    "approval": {
      "decision": "approved",
      "reviewer_id": "0190...",
      "decided_at": "2026-07-23T10:14:00.000Z",
      "candidate_payload_sha256": "hex..."
    },
    "created_at": "2026-07-23T10:15:30.123Z"
  },
  "proof": {
    "canonicalization": "RFC8785",
    "digest_algorithm": "SHA-256",
    "payload_sha256": "hex...",
    "signature_algorithm": "Ed25519",
    "key_id": "oryn-demo-2026-01",
    "signature": "base64..."
  }
}
```

Signing algorithm:

1. Rebuild the candidate and confirm its hash equals the approved
   `candidate_payload_sha256`.
2. Add the immutable approval record and validate the final payload schema.
3. Canonicalize final `payload` to RFC 8785-compatible UTF-8 bytes.
4. Compute `SHA-256(canonical_payload)`.
5. Sign the canonical payload bytes with the Ed25519 private key.
6. Write the envelope and a detached signature sidecar.
7. Immediately verify using the public key before returning success.

The MP4 is finalized before hashing. It embeds `run_id`, `commit_sha`, and a
manifest locator in metadata, then its final SHA-256 appears in the manifest.
Do not embed the finished manifest hash back into the MP4: doing so changes the
MP4 and creates a circular hash dependency.

The Oryn manifest references and hashes the Genblaze manifest rather than
replacing it. The two layers serve different purposes:

- Genblaze records provider/pipeline execution.
- Oryn binds source, outputs, approval, and publication into a signed envelope.

### 12.4 Verification

The verifier:

1. Loads the manifest and schema.
2. Resolves `key_id` to a trusted public key.
3. Canonicalizes and verifies the Ed25519 signature.
4. Recomputes every artifact SHA-256.
5. Confirms source commit, approval, and object references are present.
6. Returns a machine-readable result and a short human summary.

Exit codes for the future CLI:

- `0`: signature and all hashes valid.
- `2`: invalid input/schema.
- `3`: unknown/untrusted key.
- `4`: invalid signature.
- `5`: one or more asset hashes mismatch.
- `6`: required object unavailable.

## 13. Provider and fallback strategy

Keep provider/model selection in versioned configuration, not workflow code:

```yaml
policy_version: demo-v1
script:
  timeout_seconds: 90
  max_attempts_per_provider: 2
  chain:
    - provider: gmicloud
      model: <validated-text-model>
    - provider: <validated-fallback>
      model: <validated-text-model>
image:
  timeout_seconds: 180
  chain:
    - provider: gmicloud
      model: <validated-seedream-or-flux-model>
    - provider: <validated-fallback>
      model: <validated-image-model>
voice:
  timeout_seconds: 120
  chain:
    - provider: elevenlabs
      model: <validated-model>
    - provider: lmnt
      model: <validated-model>
score:
  optional: true
  chain:
    - provider: stability-audio
      model: <validated-model>
    - provider: gmicloud
      model: <validated-minimax-model>
video:
  enabled: false
  chain:
    - provider: gmicloud
      model: <validated-kling-model>
    - provider: runway
      model: <validated-model>
    - provider: luma
      model: <validated-model>
```

Exact model IDs are a day-zero compatibility-spike output because provider
catalogs and SDK packages change. Commit the tested policy file before the demo.

Failure classification:

| Error | Action |
|---|---|
| Validation/unsupported input | Fail without retry |
| Authentication/permission | Mark provider unavailable; use fallback |
| Rate limit | Honor retry-after once, then fallback |
| Timeout/transient 5xx | Bounded retry with jitter, then fallback |
| Content policy rejection | Do not blindly retry same prompt; require safe rewrite/review |
| Budget exceeded | Stop dispatch and mark `FAILED/BUDGET_EXCEEDED` |
| All providers exhausted | Emit normalized failure for manual retry |

Cache keys include normalized input, model, parameters, provider adapter
version, policy version, and pipeline source commit. Cache is enabled for local
development and controlled demo rehearsals; final demo runs can intentionally
bypass it when real provider execution must be visible.

## 14. Media assembly baseline

MVP assembly is deterministic:

- Hero image scaled/cropped to 1280×720.
- `zoompan` or equivalent subtle pan/zoom animation.
- Narration as the primary audio track.
- Background score mixed under voice, side-chain ducked or fixed at a safe
  level.
- Loudness normalized near an agreed web-video target.
- Burned-in captions or a subtitle track generated from the final narration
  text.
- H.264 video, AAC audio, `yuv420p`, and `faststart` for web preview.
- Maximum duration enforced by policy.

The Assembly Service records:

- FFmpeg and FFprobe versions.
- Exact command/filter graph hash.
- Input hashes.
- Output codecs, duration, dimensions, frame rate, and stream metadata.
- Final output hash.

True generated video is added only after the deterministic path passes the full
release-to-publication acceptance test.

## 15. Technology stack

### 15.1 Application stack

| Area | Choice | Why |
|---|---|---|
| Backend language | Python 3.12, pinned | Genblaze and media tooling are Python-first |
| HTTP services | FastAPI, Uvicorn, Pydantic v2 | Async ingress, validation, OpenAPI |
| Persistence | SQLAlchemy 2, Alembic, asyncpg | Explicit transactions and migrations |
| Broker client | RabbitMQ with `aio-pika` | Durable routing, acknowledgements, DLQs, publisher confirms |
| Resilience | `tenacity` + typed error mapping | Bounded retry/fallback policies |
| HTTP client | `httpx` | Async GitHub/provider/service requests |
| Pipeline SDK | `genblaze` plus only required provider extras | Multi-provider execution and manifests |
| Media | FFmpeg/FFprobe | Deterministic composition and validation |
| Cryptography | Python `cryptography` Ed25519 | Maintained signing primitives |
| JSON canonicalization | RFC 8785-compatible library, pinned and vector-tested | Stable cross-language signing bytes |
| Frontend | Next.js App Router + TypeScript | Fast dashboard delivery and server rendering |
| UI | Tailwind CSS + accessible component primitives | Rapid, consistent demo UI |
| Frontend data | Generated OpenAPI client + TanStack Query | Typed API and polling/caching |
| Frontend tests | Vitest + Playwright | Component logic and real approval flow |
| Backend tests | Pytest, pytest-asyncio, Testcontainers | Unit, async integration, real broker/database |
| Python tooling | `uv`, Ruff, mypy | Fast reproducible setup and quality gates |
| JavaScript tooling | active Node LTS + `pnpm` | Reproducible frontend workspace |

Pin all direct and transitive dependency versions in lockfiles after the
day-zero compatibility spike.

### 15.2 Platform stack

| Area | MVP choice | Notes |
|---|---|---|
| Metadata database | PostgreSQL | One cluster, isolated schemas/roles |
| Message broker | RabbitMQ | Durable queues, DLX, per-modality routing |
| Object storage | Backblaze B2 via S3-compatible API | Separate draft and published buckets |
| Local runtime | Docker Compose | Mirrors all deployable components |
| Hosted runtime | Railway | One service per Dockerfile/worker profile |
| Secrets | Railway secret variables for demo | Move signing to managed KMS/HSM for production |
| CI/CD | GitHub Actions | Test, build, scan, migrate, deploy |
| Observability | OpenTelemetry + structured JSON logs | Export to a hosted OTLP backend if available |
| Error reporting | Sentry optional | Useful for dashboard/API failures, not a source of truth |

Railway is an MVP deployment target, not an architectural dependency. All
services build as OCI images and communicate through standard PostgreSQL,
AMQP, HTTPS, and S3-compatible interfaces.

## 16. Repository structure

```text
Proj_Oryn/
├── apps/
│   └── dashboard/
├── services/
│   ├── edge/
│   ├── workflow/
│   ├── generation/
│   ├── assembly/
│   ├── provenance/
│   └── delivery/
├── packages/
│   ├── contracts/
│   │   ├── jsonschema/
│   │   └── python/
│   └── platform_py/
│       ├── messaging/
│       ├── observability/
│       └── testing/
├── infra/
│   ├── compose/
│   ├── railway/
│   └── b2/
├── tests/
│   ├── contract/
│   ├── integration/
│   └── e2e/
├── docs/
│   ├── architecture/
│   ├── Oryn_Final_Plan.md
│   └── Oryn_Microservices_Base_Plan.md
├── .env.example
├── compose.yaml
├── Makefile
└── README.md
```

Rules:

- A service has its own `pyproject.toml`, migrations, Dockerfile, tests, and
  README.
- Shared packages contain transport contracts and platform plumbing only.
- Do not share ORM models, repositories, or domain logic across services.
- Contract changes are backward compatible within a major event version.
- Each service image can be built and deployed independently.

## 17. Configuration and secrets

### 17.1 Shared operational configuration

```text
ORYN_ENV
ORYN_LOG_LEVEL
ORYN_OTEL_EXPORTER_OTLP_ENDPOINT
ORYN_RABBITMQ_URL
ORYN_SERVICE_NAME
ORYN_RELEASE_POLICY_PATH
```

### 17.2 Service-specific secrets

```text
# Edge
GITHUB_APP_ID
GITHUB_APP_PRIVATE_KEY
GITHUB_WEBHOOK_SECRET
GITHUB_OAUTH_CLIENT_ID
GITHUB_OAUTH_CLIENT_SECRET
ORYN_SESSION_SECRET

# Storage
B2_KEY_ID
B2_APP_KEY
B2_REGION
B2_DRAFT_BUCKET
B2_PUBLISHED_BUCKET
B2_EVENT_SIGNING_SECRET

# Provenance
ORYN_ED25519_PRIVATE_KEY
ORYN_SIGNING_KEY_ID

# Delivery
SLACK_WEBHOOK_URL

# Providers — only in Generation Service
GMICLOUD_API_KEY
ELEVENLABS_API_KEY
LMNT_API_KEY
STABILITY_API_KEY
RUNWAY_API_KEY
LUMA_API_KEY
```

Each service receives only the secrets it needs. Use distinct B2 application
keys:

- Generation/Assembly: write/read draft only.
- Provenance: read draft and write provenance draft prefix only.
- Delivery: read draft and write published with required retention capabilities.
- Edge: read-only presign capability as narrowly scoped as B2 permits.

Never place secrets, raw authorization headers, full provider responses, or
private keys in logs/events/manifests.

### 17.3 Minimum integration permissions

**GitHub App**

- Repository permission: `Contents: read`.
- Subscribe only to the `Release` event for the MVP.
- Accept only the intended release actions, starting with `published`.
- Use the installation token to read the release and resolve the tag/ref.
- Do not request administration, checks, workflow, or write permissions for the
  MVP.

**Backblaze B2**

- Give draft writers only list/read/write permissions on the draft bucket or
  intended prefix.
- Give Delivery read access to drafts and only the published-bucket
  capabilities needed to upload, read/check retention, and write retention.
- Give the setup/operations identity separate bucket-notification and
  bucket-retention capabilities; application workers do not need to reconfigure
  bucket policy at runtime.
- Configure an HMAC signing secret on the Event Notification rule.

Verify the final permission set against the exact APIs exercised in the day-zero
spike; provider and platform authorization surfaces can change.

## 18. Security baseline

### 18.1 Trust boundaries and controls

| Boundary | Control |
|---|---|
| GitHub → Edge | HTTPS, raw-body HMAC-SHA256 verification, event/action allowlist |
| Reviewer → Edge | GitHub OAuth, HTTP-only secure session, CSRF protection, allowlist |
| Service → service | Private network, per-service credentials, optional signed service token |
| Service → RabbitMQ | TLS in hosted environment, per-service users/vhosts/permissions |
| Service → PostgreSQL | TLS, per-service roles, schema isolation |
| Service → B2 | TLS, least-privilege app keys, private buckets |
| B2 → Delivery | HTTPS, raw-body HMAC-SHA256 verification, event ID dedupe |
| Provenance signing | Private key only in Provenance Service secret scope |

### 18.2 Additional controls

- Validate webhook signatures before JSON parsing or logging.
- Compare HMAC values in constant time.
- Store only payload hashes by default; retain full source snapshot in private B2.
- Sanitize release markdown before it becomes a prompt.
- Treat release content as untrusted prompt input; system instructions prohibit
  tool calls, secret disclosure, or instruction overrides.
- Limit release body size, scene count, prompt length, asset size, and runtime.
- Never execute repository code or release-note shell content.
- Use allowlisted FFmpeg arguments generated by code, not user-provided command
  fragments.
- Scan downloaded files and validate MIME from content, not filename.
- Use presigned GET URLs with short expiration and no list permission.
- Record approval identity, timestamp, decision, and manifest payload hash.
- Use governance retention during development if deletion flexibility is
  required; use a dedicated compliance-mode demo bucket for the immutability
  demonstration.

## 19. Reliability, idempotency, and cost control

### 19.1 Retry rules

- Webhook ingress: no provider work; persist and return immediately.
- Cheap text: up to two attempts per provider with short exponential backoff.
- Image/voice/score: one transient retry, then fallback.
- True video: no automatic same-provider duplicate after an uncertain timeout;
  poll the provider job ID first.
- Assembly: retry once only for infrastructure/I/O failure, not invalid media.
- Publication: idempotent by publication key and destination object hashes.
- Slack: bounded retries with jitter and a dead-letter record.

### 19.2 Time and cost budget

Every run policy specifies:

- `max_total_runtime_seconds`
- `max_cost_usd`
- per-step deadline
- per-provider attempt limit
- maximum number and size of artifacts
- whether score/audio-only/video stretch outputs are enabled

The Workflow Service reserves estimated cost before dispatch. Generation reports
actual or best-known cost after each provider attempt. Optional stages are
skipped when the remaining budget is insufficient.

### 19.3 Backpressure

- Separate queues prevent slow video jobs from blocking script/image/voice work.
- Worker concurrency is explicit per modality.
- Reject or postpone new runs when queue age/cost budgets exceed a threshold.
- Dashboard shows `QUEUED` separately from active provider work.

## 20. Observability

### 20.1 Correlation

Every log, trace, message, and database attempt includes:

- `service`
- `environment`
- `request_id`
- `run_id`
- `step_id`
- `message_id`
- `correlation_id`
- `provider`
- `model`
- `attempt`

Never log prompts verbatim in production by default. Log their hash and a safe
length/metadata summary.

### 20.2 Metrics

- Webhook validation failures and acknowledgement latency.
- Queue depth, oldest message age, retries, and DLQ count by queue.
- Run count and duration by state.
- Step latency/success/failure by provider and model.
- Fallback activation count.
- Estimated/actual cost by run and modality.
- Assembly duration and validation failures.
- Signature/hash verification failures.
- Publication latency and Object Lock check failures.
- Notification delivery success/retry/failure.

### 20.3 Alerts for the demo

- Any DLQ message.
- Any signature/hash mismatch.
- Published object without a completed approval.
- Queue oldest age over five minutes.
- All providers exhausted for a required modality.
- B2 event signature failure.

## 21. Testing strategy

### 21.1 Test pyramid

**Unit**

- State transition rules.
- Claim span/hash validation.
- Provider failure classification and fallback selection.
- Cost/deadline calculations.
- Canonical JSON/sign/verify functions using test vectors.
- FFmpeg command/filter construction.
- Webhook signature verification.

**Contract**

- JSON Schema compatibility for every command/event.
- Provider adapter fixtures normalized to one result model.
- Generated OpenAPI client compiles against the Edge schema.
- No new required event fields without a major contract version.

**Integration**

- PostgreSQL outbox and RabbitMQ publisher confirms.
- Consumer inbox duplicate suppression.
- Service restart between processing and acknowledgement.
- B2-compatible upload/download through a local S3 test double where possible.
- FFmpeg assembly from fixture image/audio.
- GitHub and B2 webhook fixture validation.

**End to end**

1. Inject signed GitHub fixture.
2. Use deterministic fake generation providers.
3. Assemble a real MP4.
4. Sign and verify the real artifacts.
5. Approve through the dashboard/API.
6. Publish to an integration bucket.
7. Process duplicate B2 events.
8. Assert one Slack test delivery.

**Controlled live-provider tests**

- One test per configured primary/fallback adapter.
- A deliberate invalid primary credential or injected provider failure.
- Cache disabled when testing the visible fallback behavior.
- Run manually or nightly, not on every pull request.

### 21.2 Critical chaos cases

- Duplicate GitHub delivery.
- Duplicate/out-of-order RabbitMQ message.
- Worker crash after B2 upload but before message acknowledgement.
- Provider timeout with an existing external job ID.
- Assembly pod/container restart.
- Approval submitted twice or against a stale `state_version`.
- Publication succeeds but the success event is lost.
- Duplicate B2 Event Notification.
- Modified manifest, modified MP4, and unknown signing key.

## 22. CI/CD and deployment

### 22.1 Pull-request pipeline

1. Check formatting and linting.
2. Type-check Python and TypeScript.
3. Validate event/manifest JSON Schemas.
4. Run unit tests.
5. Run integration tests with PostgreSQL and RabbitMQ containers.
6. Assemble and verify a fixture MP4.
7. Build every affected Docker image.
8. Scan dependencies and images.

Use monorepo path filters so a dashboard-only change does not rebuild the
Assembly Service.

### 22.2 Deployment flow

- `main` automatically deploys a staging environment.
- Database migrations run as a release job before new service replicas.
- Deploy consumers before producers when adding a backward-compatible event.
- Production/demo deployment is manual after the staging smoke test.
- Tag all images with Git commit SHA; record it in manifests.
- Rollback application images, never published objects.

### 22.3 Local Compose services

```text
dashboard
edge
workflow
generation-script
generation-image
generation-audio
assembly
provenance
delivery
postgres
rabbitmq
mock-provider
mock-slack
```

The generation worker entries may use the same image with different queue/start
arguments.

## 23. Three-week implementation plan

### Day 0 — compatibility and account spike

Complete before feature work:

- Install the current Genblaze core, S3 backend, and only required provider
  packages in a throwaway environment.
- Confirm the actual Python requirement, import paths, run result/manifest API,
  fallback behavior, StepCache behavior, and B2 retention support.
- Run one minimal call for script, image, voice, and score candidates.
- Pin working packages and model IDs.
- Create GitHub App, B2 account/buckets/keys, provider accounts, and Slack app.
- Request/confirm B2 Event Notifications access; keep a manual/test webhook
  fallback for development because access may require enablement.
- Select the demo repository and release.

**Exit:** a short compatibility note and committed provider policy.

### Week 1 — walking skeleton and deterministic vertical slice

**Days 1–2**

- Create monorepo, contracts package, Compose stack, service templates, health
  checks, migrations, logging, and trace IDs.
- Implement RabbitMQ envelope, inbox/outbox, retries, and DLQ once in
  `platform_py`.
- Implement fake providers and fake Slack.

**Days 3–4**

- Implement Edge GitHub fixture ingestion, verification, dedupe, release
  snapshot, and commit resolution.
- Implement Workflow state machine and script → fan-out → assembly → provenance
  preparation command flow.
- Implement minimal run list/detail endpoints.

**Days 5–7**

- Implement FFmpeg fixture assembly.
- Implement candidate-manifest hashing, approval-bound Ed25519 finalization, and
  verification.
- Implement approval and fake publication.
- Add one end-to-end test across all services.

**Week 1 exit:** a fake-provider release goes through all six services, produces
a playable MP4 and provenance candidate, waits for approval, creates a signed
manifest, and publishes to a local/test target.

### Week 2 — real providers, B2, governance

**Days 8–10**

- Implement Genblaze script/image/voice/score adapters.
- Enforce structured storyboard and grounded claims.
- Persist Genblaze manifests and artifact metadata.
- Configure fallback chains and development cache.

**Days 11–12**

- Configure draft B2 uploads and lifecycle policy.
- Configure published B2 bucket, retention, versioned key layout, and presigned
  preview.
- Implement Delivery publication verification and Object Lock checks.

**Days 13–14**

- Implement B2 signed event webhook, dedupe, Slack delivery, and retry.
- Deliberately fail each primary provider and capture evidence of fallback.
- Complete security and idempotency tests.

**Week 2 exit:** the real release produces real media, fails over, awaits human
approval, publishes immutably, and posts exactly once to Slack.

### Week 3 — dashboard, polish, demo resilience

**Days 15–17**

- Finish dashboard: run list, live stage timeline, media preview, manifest
  inspection, provider attempts, verify, approve, reject, retry.
- Add accessible loading/error/keyboard states.
- Add cost, provider, and fallback badges.

**Days 18–19**

- Add observability panels and operator runbook.
- Execute chaos scenarios and repair race/idempotency issues.
- Add optional score/audio-only output only if the main path is green.

**Days 20–21**

- Freeze dependencies/model policy and demo release.
- Rehearse the six-beat demo with a cache strategy and preflight script.
- Record the submission video and prepare Devpost material.
- Add true video generation only as a pre-generated/controlled stretch run if
  it cannot threaten the core path.

**Final exit:** two consecutive clean rehearsals from tag to Slack, plus a
verified fallback rehearsal and a verified Object Lock deletion failure.

## 24. Team split

For three people:

| Owner | Primary work |
|---|---|
| A — pipeline/backend | Workflow, Generation, provider policies, RabbitMQ |
| B — media/provenance/platform | Assembly, Provenance, B2, Delivery, CI/deploy |
| C — product/integration | Edge, GitHub App, dashboard, Slack, E2E/demo |

For two people:

- A owns Edge, Workflow, Generation, and contracts.
- B owns Assembly, Provenance, Delivery, dashboard, and deployment.
- Pair on inbox/outbox, end-to-end tests, and demo rehearsal because they cross
  every boundary.

## 25. Prioritized backlog

### P0 — must ship

- GitHub signed webhook and exact commit resolution.
- Durable idempotent run creation.
- Structured grounded storyboard.
- Image and narration generation with tested fallback.
- Deterministic FFmpeg MP4.
- Draft B2 storage.
- Signed manifest and local verification.
- Minimal dashboard preview and approval/rejection.
- Published B2 Object Lock.
- B2 signed event → exactly-once-effect Slack notification.
- End-to-end test and demo runbook.

### P1 — ship if P0 is stable

- Background score and audio-only output.
- Changelog webpage adapter.
- Cost estimation/display.
- Dashboard retry/cancel controls.
- Better captions and multiple image scenes.
- Hosted observability dashboard.

### P2 — stretch

- One true video generation path with multi-provider fallback.
- GitHub Check/commit status.
- Public verifier page.
- CLI: `oryn verify`.
- Multi-project reviewer roles.

## 26. Risks and mitigations

| Risk | Impact | Mitigation/trigger |
|---|---|---|
| Too many deployables for a small team | Integration delay | One monorepo, shared platform package, fake-provider walking skeleton first |
| Genblaze APIs/model IDs differ from idea doc | Build break | Day-zero live compatibility spike and locked policy |
| Provider rate limit/outage | Run fails | Bounded retry, fallback, provider health, visible forced-failure test |
| Video generation burns time/credits | Timeline/cost | Pan/zoom default; video worker disabled by policy |
| Duplicate webhooks/messages | Duplicate spend/publication | Delivery IDs, inbox table, idempotency keys, append-only publication |
| Cross-service state inconsistency | Stuck run | Workflow owns state; outbox/inbox; reconciliation command |
| Object Lock configured incorrectly | Cannot delete costly objects | Dedicated bucket, minimum demo retention, preflight, no broad default on drafts |
| B2 Event Notifications unavailable | Demo notification blocked | Request access on day zero; use signed test webhook only for local development |
| Manifest/MP4 circular hashing | Invalid provenance | Finalize MP4 first; sign sidecar manifest; never write manifest hash back into MP4 |
| Signing key leak | Trust loss | Narrow service scope, secret store, key ID/rotation, never log/store private key |
| LLM invents claims | Liability | Source-span schema, machine validation, human approval |
| Approval race/double click | Wrong publication | State version + idempotency key + unique publication record |
| Demo depends on live APIs | Unreliable stage run | Preflight, cached rehearsal assets, deterministic fallback demo switch |

## 27. Architecture decision records

- [ADR-001: Minimal microservices in a monorepo](./architecture/ADR-001-minimal-microservices-monorepo.md)
- [ADR-002: RabbitMQ with transactional outbox and inbox](./architecture/ADR-002-rabbitmq-outbox-inbox.md)
- [ADR-003: PostgreSQL schema isolation and two B2 buckets](./architecture/ADR-003-data-and-object-storage.md)
- [ADR-004: Canonical Ed25519 signed sidecar manifests](./architecture/ADR-004-provenance-signing.md)
- [ADR-005: Deterministic motion video for the MVP](./architecture/ADR-005-deterministic-media-mvp.md)
- [ADR-006: Docker Compose locally and Railway for the demo](./architecture/ADR-006-deployment-platform.md)

## 28. Getting-started checklist

Work through this order:

- [ ] Choose and freeze the demo repository/release.
- [ ] Finish the day-zero Genblaze/provider compatibility spike.
- [ ] Create the GitHub App and request only required permissions/events.
- [ ] Create separate B2 draft and published buckets.
- [ ] Enable lifecycle rules only on drafts.
- [ ] Enable Object Lock only on the dedicated published bucket and set a safe
      demo retention.
- [ ] Request/confirm B2 Event Notifications access.
- [ ] Create least-privilege B2 application keys per service.
- [ ] Generate Ed25519 demo key pair; store only the public key in the repo.
- [ ] Create Slack incoming webhook.
- [ ] Scaffold the monorepo and Compose dependencies.
- [ ] Define `release.detected.v1` and the run-state contracts.
- [ ] Implement shared inbox/outbox before real providers.
- [ ] Build the fake-provider walking skeleton.
- [ ] Add real provider adapters one at a time.
- [ ] Require the end-to-end test before dashboard polish or stretch video.

## 29. Open decisions to resolve on day zero

These do not block the base architecture:

1. Exact tested Genblaze versions, extras, import paths, and fallback/cache APIs.
2. Exact primary/fallback model IDs and account quotas.
3. Demo B2 region, retention period, and Event Notifications enablement.
4. Demo repository and the exact release-note source format.
5. Slack-only delivery or Slack plus changelog for P1.
6. Hosted OTLP/metrics backend, if any.
7. Whether Railway has enough temporary CPU/disk for Assembly; move only that
   service to a larger container host if measurements fail.

## 30. Demo and submission readiness

### 30.1 Three-minute demo

1. Publish a real release in the selected repository.
2. Show the run moving through script generation and parallel media stages.
3. Force the primary provider to fail and show a fallback attempt completing.
4. Preview the MP4 and candidate manifest, then approve it.
5. Verify the final signature and asset hashes; show the B2 marker-triggered
   Slack post.
6. Attempt to delete a compliance-locked published manifest and show B2 refuse.

Use an intentional failure-injection flag or provider adapter test switch. Do
not expose or alter live credentials on screen.

### 30.2 Submission artifacts

- Public working dashboard URL.
- Public GitHub repository, or the exact private-repository reviewer access
  required by the hackathon rules in the source plan.
- Provider/model list generated from the frozen policy file.
- Short explanation of Genblaze chaining, fallback, caching, custom FFmpeg step,
  manifests, verification, and replay.
- Short explanation of B2 draft lifecycle, published Object Lock, and signed
  Event Notifications.
- Three-minute working demo video using the flow above.
- Public verification key and a small downloadable example package.
- README quick start, architecture link, test instructions, and known limits.

## 31. Reference links

- [Genblaze developer guide](https://www.backblaze.com/docs/cloud-storage-genblaze-developer-guide)
- [Genblaze Python package](https://pypi.org/project/genblaze/)
- [Backblaze B2 Event Notifications reference](https://www.backblaze.com/docs/cloud-storage-event-notifications-reference-guide)
- [Backblaze B2 Object Lock](https://www.backblaze.com/docs/cloud-storage-object-lock)
- [Backblaze B2 Lifecycle Rules](https://www.backblaze.com/docs/en/cloud-storage-lifecycle-rules)
- [Backblaze B2 S3-compatible API](https://www.backblaze.com/docs/cloud-storage-s3-compatible-api)
- [GitHub webhook validation](https://docs.github.com/en/webhooks/using-webhooks/validating-webhook-deliveries)
- [GitHub webhook best practices](https://docs.github.com/en/webhooks/using-webhooks/best-practices-for-using-webhooks)
- [GitHub App permissions](https://docs.github.com/en/apps/creating-github-apps/registering-a-github-app/choosing-permissions-for-a-github-app)
- [GitHub Git tag objects](https://docs.github.com/en/rest/git/tags)
- [Railway monorepo deployment](https://docs.railway.com/deployments/monorepo)
- [Railway Docker Compose mapping](https://docs.railway.com/guides/docker-compose)
