"""Initial schema for oryn_generation."""

from alembic import op
import sqlalchemy as sa

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    op.execute("CREATE SCHEMA IF NOT EXISTS oryn_generation")

    op.create_table(
        "generation_attempts",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("run_id", sa.String(36), nullable=False),
        sa.Column("step_id", sa.String(36), nullable=False),
        sa.Column("modality", sa.String(20), nullable=False),
        sa.Column("idempotency_key", sa.String(255), nullable=False),
        sa.Column("input_hash", sa.String(64), nullable=False),
        sa.Column("policy_version", sa.String(50), nullable=False),
        sa.Column("state", sa.String(30), nullable=False, server_default="STARTED"),
        sa.Column("output_uri", sa.Text, nullable=True),
        sa.Column("output_sha256", sa.String(64), nullable=True),
        sa.Column("output_size_bytes", sa.BigInteger, nullable=True),
        sa.Column("actual_cost_microusd", sa.BigInteger, nullable=False, server_default="0"),
        sa.Column("error_code", sa.String(50), nullable=True),
        sa.Column("safe_error_message", sa.Text, nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("idempotency_key", name="uq_gen_attempt_idempotency_key"),
        schema="oryn_generation",
    )
    op.create_index("ix_gen_attempt_run_id", "generation_attempts", ["run_id"], schema="oryn_generation")
    op.create_index("ix_gen_attempt_step_id", "generation_attempts", ["step_id"], schema="oryn_generation")

    op.create_table(
        "provider_attempts",
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
        sa.Column("generation_attempt_id", sa.String(36), nullable=False),
        sa.Column("sequence", sa.Integer, nullable=False),
        sa.Column("provider", sa.String(50), nullable=False),
        sa.Column("model", sa.String(100), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("latency_ms", sa.Integer, nullable=True),
        sa.Column("estimated_cost_microusd", sa.BigInteger, nullable=True),
        sa.Column("actual_cost_microusd", sa.BigInteger, nullable=True),
        sa.Column("error_class", sa.String(30), nullable=True),
        sa.Column("fallback_from", sa.String(50), nullable=True),
        sa.Column("external_job_id_hash", sa.String(64), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        schema="oryn_generation",
    )
    op.create_index(
        "ix_provider_attempt_gen_id", "provider_attempts",
        ["generation_attempt_id"], schema="oryn_generation"
    )

    op.create_table(
        "cache_entries",
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
        sa.Column("cache_key", sa.String(255), nullable=False, unique=True),
        sa.Column("artifact_uri", sa.Text, nullable=False),
        sa.Column("artifact_sha256", sa.String(64), nullable=False),
        sa.Column("artifact_size_bytes", sa.BigInteger, nullable=False),
        sa.Column("artifact_media_type", sa.String(100), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        schema="oryn_generation",
    )

    op.create_table(
        "inbox_messages",
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
        sa.Column("message_id", sa.String(36), nullable=False, unique=True),
        sa.Column("queue", sa.String(100), nullable=False),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("processed_at", sa.DateTime(timezone=True), nullable=True),
        schema="oryn_generation",
    )

    op.create_table(
        "outbox_events",
        sa.Column("event_id", sa.String(36), primary_key=True),
        sa.Column("exchange", sa.String(100), nullable=False, server_default="oryn.events"),
        sa.Column("routing_key", sa.String(200), nullable=False),
        sa.Column("payload", sa.JSON, nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="PENDING"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True),
        schema="oryn_generation",
    )
    op.create_index(
        "ix_outbox_status", "outbox_events", ["status", "created_at"],
        schema="oryn_generation"
    )


def downgrade():
    op.drop_table("outbox_events", schema="oryn_generation")
    op.drop_table("inbox_messages", schema="oryn_generation")
    op.drop_table("cache_entries", schema="oryn_generation")
    op.drop_table("provider_attempts", schema="oryn_generation")
    op.drop_table("generation_attempts", schema="oryn_generation")
    op.execute("DROP SCHEMA IF EXISTS oryn_generation CASCADE")
