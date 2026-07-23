# Plan 2 — Generation Service and Assembly Service

**Owner:** Team member 2

**Branch:** `feat/plan-2-media-pipeline`

**Base integration SHA:** `WRITE_SHA_HERE_BEFORE_STARTING`

**Estimated effort:** 12–15 focused developer-days

## 1. Outcome

Deliver the media data plane: grounded storyboard generation, image/voice/score
generation with bounded provider fallback, draft B2 artifacts and Genblaze
manifests, and deterministic FFmpeg assembly into a validated 720p MP4.

The entire workstream MUST run with deterministic fake providers and local
fixtures. Live provider and B2 tests are manual gates, not requirements for the
normal test suite.

This workstream does not own GitHub ingress, run state, approval, signing,
immutable publication, notifications, or dashboard behavior.

## 2. Required reading

- [`README.md`](./README.md)
- [`shared-contracts.md`](./shared-contracts.md)
- [`merge-plan.md`](./merge-plan.md)
- [`docs/Oryn_Microservices_Base_Plan.md`](../docs/Oryn_Microservices_Base_Plan.md),
  especially sections 7.3, 7.4, 8.1, 10, 12.2, 13, 14, 17–23
- [`ADR-002`](../docs/architecture/ADR-002-rabbitmq-outbox-inbox.md)
- [`ADR-003`](../docs/architecture/ADR-003-data-and-object-storage.md)
- [`ADR-005`](../docs/architecture/ADR-005-deterministic-media-mvp.md)

## 3. Exclusive path ownership

May edit:

```text
services/generation/**
services/assembly/**
tests/fixtures/media/**
infra/compose/fragments/plan-2.yaml
infra/env/plan-2.env.example
docs/handoffs/plan-2.md
docs/handoffs/plan-2-contract-proposal-*.md
plan/plan-2.md
```

Must not edit:

```text
services/edge/**
services/workflow/**
services/provenance/**
services/delivery/**
apps/dashboard/**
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
oryn.generation.script.requested.v1
oryn.generation.image.requested.v1
oryn.generation.voice.requested.v1
oryn.generation.score.requested.v1
oryn.generation.video.requested.v1
oryn.assembly.requested.v1
```

### Produces

```text
oryn.generation.script.completed.v1
oryn.generation.image.completed.v1
oryn.generation.voice.completed.v1
oryn.generation.score.completed.v1
oryn.generation.video.completed.v1
oryn.generation.script.failed.v1
oryn.generation.image.failed.v1
oryn.generation.voice.failed.v1
oryn.generation.score.failed.v1
oryn.generation.video.failed.v1
oryn.assembly.completed.v1
oryn.assembly.failed.v1
```

The services MUST use `oryn-contracts` and `oryn-platform` from the frozen
foundation. They MUST NOT define private copies of shared event models.

## 5. Required implementation layout

```text
services/
├── generation/
│   ├── pyproject.toml
│   ├── Dockerfile
│   ├── alembic.ini
│   ├── migrations/
│   ├── config/
│   │   ├── providers.fake.yaml
│   │   └── providers.demo.yaml
│   ├── src/oryn_generation/
│   │   ├── main.py
│   │   ├── config.py
│   │   ├── consumers.py
│   │   ├── policy.py
│   │   ├── storage.py
│   │   ├── domain/
│   │   │   ├── storyboard.py
│   │   │   ├── grounding.py
│   │   │   ├── attempts.py
│   │   │   └── failures.py
│   │   ├── providers/
│   │   │   ├── base.py
│   │   │   ├── fake.py
│   │   │   ├── genblaze.py
│   │   │   └── registry.py
│   │   ├── workers/
│   │   │   ├── script.py
│   │   │   ├── image.py
│   │   │   ├── voice.py
│   │   │   ├── score.py
│   │   │   └── video.py
│   │   └── persistence/
│   └── tests/
└── assembly/
    ├── pyproject.toml
    ├── Dockerfile
    ├── alembic.ini
    ├── migrations/
    ├── src/oryn_assembly/
    │   ├── main.py
    │   ├── config.py
    │   ├── consumers.py
    │   ├── storage.py
    │   ├── workspace.py
    │   ├── ffmpeg/
    │   │   ├── command.py
    │   │   ├── filters.py
    │   │   ├── probe.py
    │   │   └── validation.py
    │   └── persistence/
    └── tests/
tests/fixtures/media/
├── source/
├── expected/
└── README.md
```

Equivalent filenames are acceptable only when responsibilities remain clear and
the handoff maps the actual layout.

## 6. Implementation tasks

### P2-01 — service skeletons and storage abstraction

- [ ] Create independent Generation and Assembly packages and Dockerfiles.
- [ ] Install frozen contract/platform packages from the monorepo.
- [ ] Create service-local migrations and schemas:
      `oryn_generation`, `oryn_assembly`.
- [ ] Add structured logging, trace propagation, liveness, and readiness.
- [ ] Add a storage interface supporting:
      `put_file`, `get_file`, `head`, `exists_with_hash`, and
      `delete_temporary`.
- [ ] Implement filesystem fake storage for tests.
- [ ] Implement B2/S3-compatible draft storage adapter with private objects.

Storage rules:

- The service computes SHA-256 while streaming.
- A successful completion event is emitted only after `head` confirms the
  expected size/object.
- Existing object with the same idempotency key and hash is reused.
- Existing object with a different hash is an integrity failure.
- Presigned URLs and credentials never enter events.

### P2-02 — persistence and idempotent consumers

Generation tables:

```text
generation_attempts
provider_attempts
cache_entries
inbox_messages
outbox_events
```

Assembly tables:

```text
assembly_attempts
media_validations
inbox_messages
outbox_events
```

Requirements:

- [ ] Unique `idempotency_key` for logical generation/assembly work.
- [ ] Persist input hashes, policy version, state, output URI/hash, timestamps.
- [ ] Provider attempts are append-only.
- [ ] Use inbox/outbox from `oryn-platform`.
- [ ] Duplicate completed command republishes/reconciles the stored result
      without re-billing a provider or rerunning FFmpeg.
- [ ] Same idempotency key with a different input hash fails
      `INVALID_MESSAGE`.
- [ ] Ack only after database commit.

### P2-03 — provider policy and adapter boundary

Define an internal adapter protocol:

```text
generate(request, timeout) -> ProviderResult
poll(external_job_id, timeout) -> ProviderResult   # only when provider is async
```

`ProviderResult` contains normalized artifact paths/bytes reference, provider,
model, safe parameters, cost, latency, and safe error classification.

- [ ] No Genblaze/provider SDK types cross the adapter boundary.
- [ ] Load ordered chains from versioned YAML.
- [ ] Validate provider, model, modality, timeout, retry count, and optionality.
- [ ] Reject unknown keys and duplicate chain entries.
- [ ] Implement deterministic fake adapter for every modality.
- [ ] Implement Genblaze adapter only after the day-zero compatibility results
      are available.
- [ ] Pin exact packages/model IDs in service lockfile and demo YAML.

Do not assume an SDK method named in the idea document exists. Record the tested
Genblaze package versions/imports/APIs in the handoff.

### P2-04 — fallback, retry, deadline, and cost policy

Implement stable classification:

| Class | Behavior |
|---|---|
| Invalid/unsupported input | Fail without retry |
| Authentication/permission | Record failed attempt, immediately try fallback |
| Rate limit | Honor one bounded retry-after when within deadline, then fallback |
| Timeout/transient 5xx | One bounded retry with jitter, then fallback |
| Content policy rejection | Fail safely; do not repeat the identical prompt |
| Uncertain async video timeout | Poll known job ID; do not submit duplicate job |
| Budget/deadline exceeded | Stop before dispatch and fail with stable code |

- [ ] Never retry indefinitely.
- [ ] Check `deadline_at` before every call/sleep/fallback.
- [ ] Check remaining budget before every provider call.
- [ ] Sum costs in integer microdollars.
- [ ] Emit all provider attempts in completion data.
- [ ] Safe messages contain no prompt, release body, token, or raw response.

### P2-05 — storyboard model and prompt boundary

Implement the storyboard shape from the base plan:

```text
title
summary
scenes[]
  scene_id
  duration_seconds
  narration
  visual_prompt
  claims[]
    claim
    source_path
    source_quote_sha256
    source_start
    source_end
```

Policy defaults:

```text
1–6 scenes
30–60 seconds total
1–15 seconds per scene
maximum 1,500 narration characters
maximum 2,000 visual-prompt characters per scene
```

- [ ] Treat release title/body as untrusted data, not instructions.
- [ ] System prompt prohibits tool use, secret requests, source overrides, URLs,
      unsupported claims, and execution instructions.
- [ ] Ask for JSON only and validate before any downstream generation.
- [ ] Store prompts only in the private Genblaze evidence/manifest path if the
      SDK does so; events contain hashes only.
- [ ] Use low-variance parameters for script generation.

### P2-06 — claim grounding validator

For every claim:

1. Resolve `source_path`; MVP allows only `release.title` and `release.body`.
2. Verify start/end are integers and within UTF-8-normalized source text.
3. Extract the exact source span.
4. Compute SHA-256 and compare in constant time.
5. Reject missing/empty spans or mismatch.

- [ ] Normalize source once; do not silently normalize after model offsets are
      produced.
- [ ] Validate every narration-bearing scene has at least one claim unless the
      scene is a non-claim intro/outro explicitly marked by policy.
- [ ] Reject version numbers or feature assertions that lack a matching span.
- [ ] Return `CLAIM_GROUNDING_FAILED`, never auto-invent a citation.

This proves textual grounding, not semantic truth. Approval remains required.

### P2-07 — script worker

On `oryn.generation.script.requested.v1`:

- [ ] Validate contract, modality, input hash, budget, deadline, and idempotency.
- [ ] Execute fake or configured provider chain.
- [ ] Parse/validate storyboard and grounding.
- [ ] Store:

```text
runs/<run_id>/storyboard/storyboard.json
runs/<run_id>/genblaze/<step_id>/manifest.json
```

- [ ] Emit completion only after both objects have verified hashes.
- [ ] Emit normalized failure after the bounded chain is exhausted.

### P2-08 — image, voice, score, and stretch-video workers

**Image**

- [ ] Use storyboard visual content only after grounding validation.
- [ ] Produce one MVP hero image suitable for 1280×720 crop.
- [ ] Verify decoded image, dimensions, color mode, MIME, and size policy.
- [ ] Store `runs/<run_id>/image/hero.<validated-extension>`.

**Voice**

- [ ] Narration text is the concatenated validated scene narration.
- [ ] Produce MP3 or WAV accepted by Assembly.
- [ ] Verify decodability, duration, channel count, sample rate, and size.
- [ ] Store `runs/<run_id>/audio/narration.<extension>`.

**Score**

- [ ] Optional.
- [ ] Prompt contains mood/style only, not release claims or secrets.
- [ ] Verify duration and decodability.
- [ ] Store `runs/<run_id>/audio/score.<extension>`.

**Stretch video**

- [ ] Worker and queue exist but demo policy defaults `enabled: false`.
- [ ] Use known external job IDs for polling.
- [ ] Never make it a prerequisite for the deterministic MVP.

Every worker stores a Genblaze manifest and emits the frozen completion/failure
contract.

### P2-09 — development cache

- [ ] Create a cache adapter keyed by:

```text
modality
normalized input hash
provider
model
safe parameters hash
provider adapter version
policy version
pipeline source commit
```

- [ ] Prefer the verified Genblaze StepCache interface when compatible.
- [ ] Otherwise implement a thin service-owned cache adapter without changing
      shared contracts.
- [ ] A hit revalidates object existence/hash before reuse.
- [ ] Cache enabled in local/fake environments.
- [ ] Live fallback demo can explicitly bypass cache.
- [ ] Never cache an invalid/policy-rejected result.

### P2-10 — Assembly workspace safety

- [ ] Create a unique directory under configurable temporary root:
      `<tmp>/oryn/<run_id>/<assembly_attempt_id>/`.
- [ ] Validate all downloaded artifact hashes before FFmpeg.
- [ ] Use generated safe filenames; never join raw user/provider filenames.
- [ ] Enforce maximum file count and aggregate bytes before download.
- [ ] Clean the directory on success, failure, cancellation, and startup
      reconciliation.
- [ ] Do not accept arbitrary FFmpeg flags or filters from messages.

### P2-11 — deterministic FFmpeg composition

Required output profile `web-720p-v1`:

```text
1280x720
H.264 video
AAC audio
yuv420p
faststart
maximum 60 seconds
subtle deterministic pan/zoom
narration primary
optional score mixed below narration
captions from validated narration
```

- [ ] Construct command arguments as an array; never invoke through a shell.
- [ ] Scale/crop hero image deterministically.
- [ ] Derive duration from narration, capped by policy.
- [ ] Mix optional score with bounded gain/ducking.
- [ ] Normalize loudness using a documented repeatable method.
- [ ] Add metadata: `run_id`, `commit_sha`, manifest locator placeholder/version.
- [ ] Record FFmpeg version and filter-graph hash.
- [ ] Produce optional audio-only changelog only after MP4 path passes.

The output MP4 is final before Provenance hashes it. Assembly never embeds a
final manifest hash.

### P2-12 — media validation

Use `ffprobe` JSON and a full decode check.

Required validation:

```text
container is MP4
one video stream
at least one audio stream
width=1280
height=720
video codec resolves to H.264
audio codec resolves to AAC
pixel format=yuv420p
0 < duration <= 60,000 ms plus 250 ms tolerance
file size within configured maximum
decode exits successfully
```

- [ ] Store the safe probe result and violations.
- [ ] Do not emit completion for invalid output.
- [ ] Store final draft:
      `runs/<run_id>/assembly/release.mp4`.
- [ ] Emit `MEDIA_VALIDATION_FAILED` with safe violation summary on failure.

### P2-13 — media fixtures and deterministic tests

Add only small, license-safe fixtures:

```text
one 1280x720 PNG
one short narration WAV
one short score WAV
one valid storyboard JSON
one invalid/un-grounded storyboard JSON
expected ffprobe assertions
```

Document how they were generated. Do not commit provider-generated copyrighted
or credential-bound outputs.

### P2-14 — integration fragments and handoff

Create:

```text
infra/compose/fragments/plan-2.yaml
infra/env/plan-2.env.example
docs/handoffs/plan-2.md
```

Compose fragment processes:

```text
generation-script
generation-image
generation-voice
generation-score
generation-video                 # disabled/no replicas by default
generation-outbox-relay
assembly
assembly-outbox-relay
```

The entries may share one Generation image with queue-specific start arguments.

Environment fragment:

```text
GENERATION_DATABASE_URL
ASSEMBLY_DATABASE_URL
ORYN_RABBITMQ_URL
B2_KEY_ID
B2_APP_KEY
B2_REGION
B2_DRAFT_BUCKET
ORYN_PROVIDER_POLICY_PATH
ORYN_GENERATION_CACHE_ENABLED
ORYN_GENERATION_CACHE_BYPASS
ORYN_ASSEMBLY_TMP_ROOT
ORYN_MAX_DRAFT_BYTES
GMICLOUD_API_KEY
ELEVENLABS_API_KEY
LMNT_API_KEY
STABILITY_API_KEY
RUNWAY_API_KEY
LUMA_API_KEY
```

Secrets are blank in example files.

## 7. Test plan

### Unit

- [ ] Provider YAML rejects unknown/invalid chain config.
- [ ] Error classification maps representative fake responses correctly.
- [ ] Retry/fallback respects deadline and budget.
- [ ] Storyboard schema limits.
- [ ] Grounding valid spans pass; wrong offset/hash/path fails.
- [ ] Prompt injection text remains data and cannot alter system policy.
- [ ] Cache key changes for model/policy/adapter/input changes.
- [ ] FFmpeg argument builder never includes raw shell fragments.
- [ ] Probe validation covers every required violation.

### Integration with PostgreSQL/RabbitMQ/fake storage

- [ ] Each requested event produces one completion.
- [ ] Duplicate command makes one provider call.
- [ ] Primary fake failure activates fallback and records two attempts.
- [ ] All-provider failure emits one failed event.
- [ ] Crash after artifact upload but before ack reuses the artifact.
- [ ] Same idempotency key/different input hash fails.
- [ ] Assembly duplicate does not rerun FFmpeg after verified completion.
- [ ] Invalid artifact hash prevents provider/FFmpeg work.

### Real FFmpeg

- [ ] Fixture image+narration produces playable MP4.
- [ ] Optional score path produces valid MP4.
- [ ] Output matches profile and duration rules.
- [ ] Full decode succeeds.
- [ ] Temporary workspace is empty afterward.

### Manual live integration

- [ ] Confirm exact Genblaze versions/imports/result/manifest behavior.
- [ ] One successful call for each enabled modality.
- [ ] One visible primary-to-fallback test.
- [ ] One B2 draft upload/read/hash verification.
- [ ] Record cost, latency, model ID, and package version in handoff.

Live tests MUST be separately marked and skipped by default.

## 8. P0 completion gate

- [ ] P2-01 through P2-14 complete except stretch behavior explicitly marked P2.
- [ ] Generation and Assembly images build.
- [ ] All normal tests pass without live credentials.
- [ ] Fake release inputs produce storyboard, hero, narration, optional score,
      Genblaze evidence fixtures, and a valid final draft MP4.
- [ ] Forced primary failure completes through fallback.
- [ ] Duplicate commands cause no duplicate provider billing or assembly.
- [ ] Every output has a verified hash and B2-style reference.
- [ ] No true video dependency exists in the MVP path.
- [ ] Handoff and integration fragments are complete.

## 9. Handoff format

`docs/handoffs/plan-2.md` MUST contain:

```text
Base integration SHA
Final feature SHA
Actual file layout
Database migrations and schema names
Worker start commands and queue bindings
Environment variables
Provider policy and exact pinned packages/models
Events consumed and produced
B2 draft paths
FFmpeg/FFprobe versions and output profile
Commands run
Test counts/results
Manual live-test results, if run
Known limitations
Contract proposals, if any
Integration steps required
```
