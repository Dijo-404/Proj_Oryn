"""Create the Workflow-owned Phase 1 tables.

Revision ID: 0001_workflow
Revises:
"""

import sqlalchemy as sa
from alembic import op

revision = "0001_workflow"
down_revision = None
branch_labels = None
depends_on = None
SCHEMA = "oryn_workflow"


def upgrade() -> None:
    op.create_table(
        "runs",
        sa.Column("id", sa.String(26), primary_key=True),
        sa.Column("project_id", sa.String(36), nullable=False),
        sa.Column("repository_full_name", sa.String(255), nullable=False),
        sa.Column("github_release_id", sa.BigInteger(), nullable=False),
        sa.Column("tag_name", sa.String(255), nullable=False),
        sa.Column("commit_sha", sa.String(40), nullable=False),
        sa.Column("source_snapshot", sa.JSON(), nullable=False),
        sa.Column("source_snapshot_uri", sa.Text(), nullable=False),
        sa.Column("source_snapshot_sha256", sa.String(64), nullable=False),
        sa.Column("state", sa.String(32), nullable=False),
        sa.Column("failed_stage", sa.String(64)),
        sa.Column("state_version", sa.Integer(), nullable=False),
        sa.Column("policy_version", sa.String(64), nullable=False),
        sa.Column("estimated_cost_microusd", sa.BigInteger(), nullable=False),
        sa.Column("actual_cost_microusd", sa.BigInteger(), nullable=False),
        sa.Column("deadline_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("artifacts", sa.JSON(), nullable=False),
        sa.Column("genblaze_manifests", sa.JSON(), nullable=False),
        sa.Column("candidate_manifest", sa.JSON()),
        sa.Column("candidate_payload_sha256", sa.String(64)),
        sa.Column("final_manifest", sa.JSON()),
        sa.Column("detached_signature", sa.JSON()),
        sa.Column("publication_id", sa.String(26), unique=True),
        sa.Column("publication", sa.JSON()),
        sa.Column("notification", sa.JSON()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("published_at", sa.DateTime(timezone=True)),
        sa.UniqueConstraint(
            "project_id", "github_release_id", "commit_sha", name="uq_runs_release_commit"
        ),
        schema=SCHEMA,
    )
    op.create_table(
        "run_steps",
        sa.Column("id", sa.String(26), primary_key=True),
        sa.Column("run_id", sa.String(26), nullable=False),
        sa.Column("step_type", sa.String(64), nullable=False),
        sa.Column("state", sa.String(32), nullable=False),
        sa.Column("input_hash", sa.String(64), nullable=False),
        sa.Column("idempotency_key", sa.String(512), nullable=False, unique=True),
        sa.Column("output_artifact", sa.JSON()),
        sa.Column("evidence_artifact", sa.JSON()),
        sa.Column("attempt_count", sa.Integer(), nullable=False),
        sa.Column("required", sa.Boolean(), nullable=False),
        sa.Column("provider", sa.String(128)),
        sa.Column("model", sa.String(255)),
        sa.Column("actual_cost_microusd", sa.BigInteger(), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True)),
        sa.Column("finished_at", sa.DateTime(timezone=True)),
        sa.Column("error_code", sa.String(64)),
        sa.UniqueConstraint("run_id", "step_type", "attempt_count", name="uq_step_attempt"),
        schema=SCHEMA,
    )
    op.create_table(
        "approvals",
        sa.Column("id", sa.String(26), primary_key=True),
        sa.Column("run_id", sa.String(26), nullable=False, unique=True),
        sa.Column("decision", sa.String(16), nullable=False),
        sa.Column("reviewer_id", sa.String(36), nullable=False),
        sa.Column("reason", sa.Text()),
        sa.Column("candidate_payload_sha256", sa.String(64), nullable=False),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("idempotency_key", sa.String(255), nullable=False, unique=True),
        schema=SCHEMA,
    )
    op.create_table(
        "run_failures",
        sa.Column("id", sa.String(26), primary_key=True),
        sa.Column("run_id", sa.String(26), nullable=False),
        sa.Column("step_id", sa.String(26), nullable=False),
        sa.Column("stage", sa.String(128), nullable=False),
        sa.Column("code", sa.String(64), nullable=False),
        sa.Column("retryable", sa.Boolean(), nullable=False),
        sa.Column("safe_message", sa.Text(), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        schema=SCHEMA,
    )
    op.create_table(
        "inbox_messages",
        sa.Column("message_id", sa.String(128), primary_key=True),
        sa.Column("processed_at", sa.DateTime(timezone=True), nullable=False),
        schema=SCHEMA,
    )
    op.create_table(
        "outbox_events",
        sa.Column("event_id", sa.String(128), primary_key=True),
        sa.Column("event_type", sa.String(255), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column("state", sa.String(32), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("next_attempt_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("published_at", sa.DateTime(timezone=True)),
        sa.Column("last_error", sa.Text()),
        schema=SCHEMA,
    )
    op.create_table(
        "idempotency_records",
        sa.Column("id", sa.String(26), primary_key=True),
        sa.Column("scope", sa.String(128), nullable=False),
        sa.Column("idempotency_key", sa.String(255), nullable=False),
        sa.Column("request_sha256", sa.String(64), nullable=False),
        sa.Column("response", sa.JSON()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("scope", "idempotency_key", name="uq_idempotency_scope"),
        schema=SCHEMA,
    )


def downgrade() -> None:
    for table in (
        "idempotency_records",
        "outbox_events",
        "inbox_messages",
        "run_failures",
        "approvals",
        "run_steps",
        "runs",
    ):
        op.drop_table(table, schema=SCHEMA)
