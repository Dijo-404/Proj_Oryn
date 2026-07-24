# Oryn Workflow Service

Workflow is the sole writer of run state. It consumes frozen result events,
stores only artifact references, and writes every consequence through its local
transactional outbox.

Processes:

```text
python -m oryn_workflow.main api
python -m oryn_workflow.main consumer
python -m oryn_workflow.main relay
python -m oryn_workflow.main reconcile
```

Run migrations with `uv run alembic upgrade head`. The database role must own
only the `oryn_workflow` schema.
