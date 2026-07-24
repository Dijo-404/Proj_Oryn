# Oryn Edge Service

Edge is the only public backend. It verifies GitHub release webhooks over their
raw bytes, resolves tags with the GitHub App, stores a normalized source
snapshot, and commits a delivery row plus outbox event before returning `202`.
It also owns reviewer OAuth/session/CSRF controls and proxies the frozen `/v1`
run API to Workflow.

Processes:

```text
python -m oryn_edge.main api
python -m oryn_edge.main relay
```

Run migrations with `uv run alembic upgrade head`. The database role must own
only the `oryn_edge` schema.
