# Oryn

Oryn turns GitHub release notes into reviewed, provenance-signed release media.
The monorepo contains the Edge and Workflow control plane, deterministic media
generation and assembly, provenance and delivery services, and a Next.js review
dashboard.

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
