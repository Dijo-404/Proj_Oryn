"""Initial schema for oryn_assembly."""

from alembic import op
import sqlalchemy as sa

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    op.execute("CREATE SCHEMA IF NOT EXISTS oryn_assembly")

    op.create_table(
        "assembly_attempts",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("run_id", sa.String(36), nullable=False),
        sa.Column("step_id", sa.String(36), nullable=False),
        sa.Column("idempotency_key", sa.String(255), nullable=False),
        sa.Column("input_set_hash", sa.String(64), nullable=False),
        sa.Column("state", sa.String(30), nullable=False, server_default="STARTED"),
        sa.Column("output_uri", sa.Text, nullable=True),
        sa.Column("output_sha256", sa.String(64), nullable=True),
        sa.Column("output_size_bytes", sa.BigInteger, nullable=True),
        sa.Column("ffmpeg_version", sa.String(100), nullable=True),
        sa.Column("filter_graph_sha256", sa.String(64), nullable=True),
        sa.Column("error_code", sa.String(50), nullable=True),
        sa.Column("safe_error_message", sa.Text, nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("idempotency_key", name="uq_asm_attempt_idempotency_key"),
        schema="oryn_assembly",
    )
    op.create_index("ix_asm_attempt_run_id", "assembly_attempts", ["run_id"], schema="oryn_assembly")

    op.create_table(
        "media_validations",
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
        sa.Column("assembly_attempt_id", sa.String(36), nullable=False),
        sa.Column("valid", sa.Boolean, nullable=False),
        sa.Column("duration_ms", sa.Float, nullable=True),
        sa.Column("width", sa.Integer, nullable=True),
        sa.Column("height", sa.Integer, nullable=True),
        sa.Column("video_codec", sa.String(50), nullable=True),
        sa.Column("audio_codec", sa.String(50), nullable=True),
        sa.Column("violations", sa.JSON, nullable=False, server_default="[]"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        schema="oryn_assembly",
    )

    op.create_table(
        "inbox_messages",
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
        sa.Column("message_id", sa.String(36), nullable=False, unique=True),
        sa.Column("queue", sa.String(100), nullable=False),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("processed_at", sa.DateTime(timezone=True), nullable=True),
        schema="oryn_assembly",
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
        schema="oryn_assembly",
    )


def downgrade():
    op.drop_table("outbox_events", schema="oryn_assembly")
    op.drop_table("inbox_messages", schema="oryn_assembly")
    op.drop_table("media_validations", schema="oryn_assembly")
    op.drop_table("assembly_attempts", schema="oryn_assembly")
    op.execute("DROP SCHEMA IF EXISTS oryn_assembly CASCADE")
