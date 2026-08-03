# Oryn

Oryn turns GitHub release notes into reviewed, provenance-signed release media.
The monorepo contains the Edge and Workflow control plane, deterministic media
generation and assembly, provenance and delivery services, and a Next.js review
dashboard.

## Demo

[Watch the Oryn workflow demo on YouTube](https://youtu.be/1_T0avAiBSM)

The demo follows a release from the review dashboard through its generation
pipeline, provenance proof, human approval checkpoint, and delivery package.

## Workflow

```mermaid
graph TD
    A[GitHub release tag] --> B[Edge service<br/>Validate webhook and capture release]
    B --> C[Workflow control plane<br/>Apply policy and cost limits]
    C --> D[Parse release notes<br/>Create grounded storyboard]
    D --> E[Generate visuals]
    D --> F[Generate narration]
    D --> G[Generate score]
    E --> H[Deterministic media assembly<br/>FFmpeg]
    F --> H
    G --> H
    H --> I[Provenance service<br/>SHA-256 manifest and Ed25519 signature]
    I --> J{Human review}
    J -->|Request changes| K[Keep as draft<br/>Revise or expire]
    K --> C
    J -->|Approve| L[Publish final media and manifest<br/>Backblaze B2 Object Lock]
    L --> M[B2 event notification]
    M --> N[Delivery service<br/>Slack, changelog, or webhook]
```

## How it works

1. **Capture the source.** A GitHub release webhook starts a run tied to the
   repository, release tag, and exact commit SHA.
2. **Apply policy before generation.** The workflow service enforces the active
   policy version, provider rules, retry limits, and maximum run cost.
3. **Ground the story.** Release notes are converted into a structured
   storyboard so generated claims remain traceable to the source release.
4. **Generate in parallel.** Visuals, narration, and the background score run as
   independent jobs with provider fallback policies.
5. **Assemble deterministically.** FFmpeg combines the approved inputs into a
   reproducible media package instead of relying on an opaque final video step.
6. **Create verifiable proof.** Oryn hashes every artifact and signs its
   canonical manifest with Ed25519, binding the output to its release metadata.
7. **Require a human decision.** Reviewers inspect pipeline attempts, costs,
   artifacts, and provenance in the dashboard. Nothing publishes automatically.
8. **Publish and notify.** Approved artifacts are stored under B2 Object Lock;
   B2 events then trigger downstream delivery without polling.

## Advantages

- **Faster release communication:** turns routine changelogs into reusable visual
  media without requiring a writer, designer, and editor for every release.
- **Safer AI output:** grounding, policy limits, and a mandatory approval gate
  reduce the risk of publishing an invented or misleading feature claim.
- **Auditable by design:** hashes, signed manifests, provider/model metadata, and
  the source commit create a durable evidence trail for every artifact.
- **Resilient generation:** independent workers, retry policy, and provider
  fallback keep a single model outage from stopping the entire pipeline.
- **Predictable operations:** cost ceilings and deterministic assembly make runs
  easier to test, reproduce, and budget.
- **Immutable publishing:** B2 Object Lock protects approved media and manifests
  from later replacement or deletion during the configured retention period.

## What makes Oryn unique

Oryn is not only a text-to-video wrapper. It combines media generation with a
release control plane and a cryptographic publication chain:

| Capability      | Oryn's approach                                                                                            |
| --------------- | ---------------------------------------------------------------------------------------------------------- |
| Source fidelity | Binds the run to a GitHub release and exact commit, then grounds the storyboard in those inputs.           |
| Generation      | Coordinates specialized visual, voice, and score providers with explicit fallback and cost policy.         |
| Assembly        | Uses deterministic FFmpeg composition for a reproducible final artifact.                                   |
| Governance      | Places a human approval or rejection checkpoint before any public delivery.                                |
| Provenance      | Signs a canonical SHA-256 manifest with Ed25519, proving both integrity and producer identity.             |
| Storage         | Separates disposable drafts from immutable, Object-Locked published artifacts.                             |
| Delivery        | Uses B2 event notifications to fan out approved releases without polling or fragile cron jobs.             |
| Reliability     | Uses durable service boundaries and outbox/inbox messaging patterns to make asynchronous work recoverable. |

## Run locally

Requirements: Docker with Compose.

```bash
cp .env.example .env
make up
```

The local stack uses fake media providers and filesystem draft storage. Open:

- Dashboard: <http://localhost:3000>
- Edge API: <http://localhost:8080/health/ready>
- Provenance: <http://localhost:8084/health/ready>
- Delivery: <http://localhost:8085/health/ready>
- RabbitMQ management: <http://localhost:15673>

Use `make ps`, `make logs`, and `make down` to inspect or stop the stack. Run
the non-live test suite with `make test`.

## Live Genblaze and B2 verification

The production generation path uses pinned Genblaze GMICloud connectors and
private Backblaze B2 draft storage. Exact SDK/model versions, required secrets,
Object Lock setup, and credential-gated proof commands are documented in
[`docs/live-integrations.md`](docs/live-integrations.md).

## Deploy on Railway

The repository-root Railway service builds the public dashboard through the
checked-in `railway.json` and root `Dockerfile`. The remaining APIs and workers
are separate Railway services because Railway maps Compose services to
individual containers. See
[`docs/deployment-railway.md`](docs/deployment-railway.md) for the exact setup.
