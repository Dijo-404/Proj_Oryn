# Railway deployment

Oryn is a monorepo. Railway does not run `compose.yaml` as one container; each
Compose service maps to a separate Railway service. The repository-root
deployment is intentionally the public dashboard.

## Fix the current dashboard deployment

The root `railway.json` selects the root `Dockerfile`, which builds
`apps/dashboard` using its production Next.js standalone output. Keep the
Railway service Root Directory set to `/` and redeploy the latest commit.

Before the final dashboard build, add this Railway variable:

```text
NEXT_PUBLIC_ORYN_EDGE_BASE_URL=https://<edge-public-domain>
```

This is a browser-visible build variable, not a secret. It must be present when
Next.js builds the dashboard. Generate a public domain for the dashboard after
the deployment passes its `/login` health check.

## Add the backend services

Create PostgreSQL and RabbitMQ services first. Then create one GitHub-backed
Railway service per Oryn process. Services whose Dockerfiles copy shared
packages must keep Root Directory `/` and set the listed Dockerfile path:

| Railway service | Dockerfile path | Public | Health check |
|---|---|---:|---|
| `edge` | `/services/edge/Dockerfile` | Yes | `/health/live` |
| `workflow` | `/services/workflow/Dockerfile` | No | `/health/live` |
| `generation-*` | `/services/generation/Dockerfile` | No | None (worker) |
| `assembly` | `/services/assembly/Dockerfile` | No | None (worker) |

`provenance` and `delivery` are isolated packages. Set their Root Directory to
`/services/provenance` and `/services/delivery` respectively so Railway detects
the Dockerfile inside each directory. Expose Delivery publicly when enabling
the B2 webhook at `/webhooks/b2`.

Create separate services from the generation image for `script`, `image`,
`voice`, `score`, and `outbox-relay`, overriding each start command with:

```text
--queue <queue-name>
```

Railway provides private DNS between services. Replace the local Compose host
names in database, RabbitMQ, Workflow, and Edge URLs with Railway reference
variables/private domains. Run the database migrations as pre-deploy commands
before enabling consumers.

Never commit GMICloud, B2, GitHub, signing, database, RabbitMQ, or session
credentials. Store them in Railway Variables.
