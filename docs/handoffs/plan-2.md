# Plan 2 Handoff Document

**Status:** Implementation complete (P2-01 through P2-14, excluding stretch video)

## Base integration SHA

`WRITE_SHA_HERE_BEFORE_STARTING` (Plan 2 started from the cloned repo with no Plan 1 foundation)

## Final feature SHA

Run `git rev-parse HEAD` on branch `feat/plan-2-media-pipeline` after final commit.

## Actual File Layout

```text
packages/
├── contracts/
│   ├── pyproject.toml
│   └── src/oryn_contracts/
│       ├── __init__.py
│       └── models.py          — All shared Pydantic v2 models (ArtifactRef, ProviderAttempt, etc.)
└── platform_py/
    ├── pyproject.toml
    └── src/oryn_platform/
        ├── __init__.py
        ├── health.py          — Liveness/readiness probe helpers
        ├── logging.py         — Structlog with trace propagation
        └── messaging.py       — RabbitMQ consumer base, inbox/outbox, outbox relay

services/
├── generation/
│   ├── pyproject.toml
│   ├── Dockerfile
│   ├── alembic.ini
│   ├── config/
│   │   ├── providers.fake.yaml   — Fake provider chain (all modalities)
│   │   └── providers.demo.yaml   — Live provider chain (model IDs TBD after compat test)
│   ├── migrations/versions/0001_initial.py
│   └── src/oryn_generation/
│       ├── main.py            — Entrypoint, --queue argument
│       ├── config.py          — Pydantic Settings
│       ├── policy.py          — YAML provider policy loader/validator
│       ├── storage.py         — StorageBackend protocol, FilesystemStorage, B2Storage
│       ├── domain/
│       │   ├── storyboard.py  — Storyboard + Scene + Claim models, policy limits
│       │   ├── grounding.py   — Claim grounding validator (constant-time SHA-256)
│       │   ├── attempts.py    — AttemptRecord tracking
│       │   └── failures.py    — ErrorClass enum, retry/fallback policy, HTTP classification
│       ├── providers/
│       │   ├── base.py        — ProviderAdapter protocol, ProviderResult
│       │   ├── fake.py        — Deterministic fake for all modalities
│       │   ├── genblaze.py    — Stub (NotImplementedError until day-zero compat)
│       │   └── registry.py    — Build chain from policy
│       ├── workers/
│       │   ├── script.py      — Script worker (P2-07)
│       │   ├── image.py       — Image worker (P2-08)
│       │   ├── voice.py       — Voice worker (P2-08)
│       │   ├── score.py       — Score worker (P2-08, optional)
│       │   ├── video.py       — Video worker stub (disabled, 0 replicas)
│       │   └── outbox.py      — Outbox relay runner
│       └── persistence/
│           └── models.py      — SQLAlchemy async models
└── assembly/
    ├── pyproject.toml
    ├── Dockerfile
    ├── alembic.ini
    ├── migrations/versions/0001_initial.py
    └── src/oryn_assembly/
        ├── main.py            — Entrypoint
        ├── config.py          — Pydantic Settings
        ├── consumers.py       — Main assembly consumer (P2-10, P2-11, P2-12)
        ├── storage.py         — Storage adapter (independent copy)
        ├── workspace.py       — Safe workspace with hash validation (P2-10)
        └── ffmpeg/
            ├── command.py     — FFmpeg argument list builder (never shell)
            ├── filters.py     — Deterministic filter graph (Ken Burns, loudnorm, score duck)
            ├── probe.py       — ffprobe JSON wrapper + full decode check
            └── validation.py  — All web-720p-v1 constraint checks

tests/fixtures/media/
├── source/
│   ├── test_hero_1280x720.png   — Programmatic gradient PNG
│   ├── narration.wav            — 3s 440 Hz sine, mono, 44100 Hz, 16-bit
│   ├── score.wav                — 3s 220 Hz sine, mono, 44100 Hz, 16-bit
│   ├── storyboard_valid.json    — Valid storyboard with grounded claims
│   └── storyboard_invalid.json  — Storyboard with corrupted claim hash
├── expected/
│   └── ffprobe_assertions.json  — Expected ffprobe values for assembled MP4
├── generate_fixtures.py         — Fixture generator script
└── README.md

infra/
├── compose/fragments/plan-2.yaml
└── env/plan-2.env.example
```

## Database Migrations and Schema Names

| Service | Schema | Migration |
|---|---|---|
| Generation | `oryn_generation` | `migrations/versions/0001_initial.py` |
| Assembly | `oryn_assembly` | `migrations/versions/0001_initial.py` |

Run migrations:
```bash
# Generation
cd services/generation
GENERATION_DATABASE_URL=postgresql+asyncpg://... alembic upgrade head

# Assembly
cd services/assembly
ASSEMBLY_DATABASE_URL=postgresql+asyncpg://... alembic upgrade head
```

## Worker Start Commands and Queue Bindings

| Process | Command | Queue |
|---|---|---|
| Script | `python -m oryn_generation.main --queue script` | `oryn.commands.generation.script` |
| Image | `python -m oryn_generation.main --queue image` | `oryn.commands.generation.image` |
| Voice | `python -m oryn_generation.main --queue voice` | `oryn.commands.generation.voice` |
| Score | `python -m oryn_generation.main --queue score` | `oryn.commands.generation.score` |
| Video | `python -m oryn_generation.main --queue video` | `oryn.commands.generation.video` (0 replicas) |
| Outbox Relay | `python -m oryn_generation.main --queue outbox-relay` | — |
| Assembly | `python -m oryn_assembly.main` | `oryn.commands.assembly` |

## Environment Variables

See `infra/env/plan-2.env.example` for the full list.

Critical variables:
- `GENERATION_DATABASE_URL` — PostgreSQL DSN for `oryn_generation` schema
- `ASSEMBLY_DATABASE_URL` — PostgreSQL DSN for `oryn_assembly` schema
- `ORYN_RABBITMQ_URL` — RabbitMQ DSN
- `ORYN_PROVIDER_POLICY_PATH` — Path to provider chain YAML
- `ORYN_STORAGE_BACKEND` — `filesystem` (tests) or `b2` (production)
- `B2_KEY_ID`, `B2_APP_KEY`, `B2_REGION`, `B2_DRAFT_BUCKET` — B2 credentials

## Provider Policy and Pinned Packages

**Current status:** `providers.fake.yaml` is the active policy (all modalities, fake adapter).

`providers.demo.yaml` contains placeholder model IDs. **MUST NOT be activated until:**
1. Genblaze/ElevenLabs/Stability SDK versions are pinned in `pyproject.toml`.
2. Exact import paths, API methods, and result shapes are tested.
3. Model IDs are confirmed working.
4. This section is updated with exact versions.

**TODO (day-zero compat):** Record here:
- Genblaze package: `FILL_IN` (e.g. `gmicloud==X.Y.Z`)
- ElevenLabs package: `FILL_IN`
- LMNT package: `FILL_IN`
- Stability AI package: `FILL_IN`

## Events Consumed

| Event type | Consumer |
|---|---|
| `oryn.generation.script.requested.v1` | Generation Script Worker |
| `oryn.generation.image.requested.v1` | Generation Image Worker |
| `oryn.generation.voice.requested.v1` | Generation Voice Worker |
| `oryn.generation.score.requested.v1` | Generation Score Worker |
| `oryn.generation.video.requested.v1` | Generation Video Worker (disabled) |
| `oryn.assembly.requested.v1` | Assembly Consumer |

## Events Produced

| Event type | Producer |
|---|---|
| `oryn.generation.script.completed.v1` | Script Worker |
| `oryn.generation.script.failed.v1` | Script Worker |
| `oryn.generation.image.completed.v1` | Image Worker |
| `oryn.generation.image.failed.v1` | Image Worker |
| `oryn.generation.voice.completed.v1` | Voice Worker |
| `oryn.generation.voice.failed.v1` | Voice Worker |
| `oryn.generation.score.completed.v1` | Score Worker |
| `oryn.generation.score.failed.v1` | Score Worker |
| `oryn.generation.video.failed.v1` | Video Worker (always fails in MVP) |
| `oryn.assembly.completed.v1` | Assembly Consumer |
| `oryn.assembly.failed.v1` | Assembly Consumer |

## B2 Draft Paths

```
runs/<run_id>/storyboard/storyboard.json
runs/<run_id>/image/hero.<ext>
runs/<run_id>/audio/narration.<ext>
runs/<run_id>/audio/score.<ext>
runs/<run_id>/assembly/release.mp4
runs/<run_id>/genblaze/<step_id>/manifest.json
```

## FFmpeg/FFprobe Versions and Output Profile

**Output profile:** `web-720p-v1`

| Parameter | Value |
|---|---|
| Resolution | 1280×720 |
| Video codec | H.264 (libx264) |
| Audio codec | AAC |
| Pixel format | yuv420p |
| Max duration | 60,000ms + 250ms tolerance |
| Faststart | Yes (moov atom at front) |
| Pan/zoom | Deterministic Ken Burns (1.05x scale, 0.0001 speed) |
| Loudness | EBU R128: I=-16 LRA=11 TP=-1.5 |
| Score mix | Ducked -12 dB below narration |

FFmpeg version: Run `ffmpeg -version` and record here. Required: ≥ 6.0.
FFprobe version: Run `ffprobe -version` and record here.

## Test Counts / Results

Run with:
```bash
# Generation unit tests
cd services/generation && pip install -e ".[test]" && pytest tests/unit/ -v

# Assembly unit tests
cd services/assembly && pip install -e ".[test]" && pytest tests/unit/ -v

# Assembly FFmpeg tests (requires ffmpeg binary)
cd services/assembly && pytest tests/ffmpeg/ -v -m ffmpeg
```

Results: **TBD** (run against PostgreSQL + RabbitMQ for integration tests).

## Manual Live-Test Results

Not run. Live tests require:
- Real Genblaze/provider API keys
- B2 bucket with credentials
- Mark live tests: `pytest -m live`

Record results here after running.

## Known Limitations

1. **Genblaze adapters are stubs.** `providers/genblaze.py` raises `NotImplementedError`. Implement only after day-zero compat test.
2. **Video generation is disabled.** Video worker always returns `UNSUPPORTED_INPUT`. Activate after MVP is stable (ADR-005).
3. **Platform package stubs.** `packages/contracts/` and `packages/platform_py/` are minimal stubs since Plan 1 has not been implemented. The outbox relay and RabbitMQ consumer are partially wired — integration tests require real RabbitMQ.
4. **Audio-only changelog.** Not yet implemented (noted as optional in the plan).
5. **Development cache.** Cache adapter is stubbed out; `cache_entries` table exists but lookup/store logic is not connected to workers. Implement as P2-09 follow-up.

## Contract Proposals

None. All events follow `shared-contracts.md` exactly.

## Integration Steps Required

When integrating with Plan 1 (foundation):
1. Replace `packages/contracts/` and `packages/platform_py/` stubs with the Plan 1 versions.
2. Update `pyproject.toml` dependencies in both services.
3. Wire the `RabbitMQConsumerBase` into each worker's `run()` method.
4. Connect `OutboxRelay` to each service's database session factory.
5. Run database migrations against shared PostgreSQL cluster.
6. Bind queues to the exchanges defined in `shared-contracts.md §6`.
