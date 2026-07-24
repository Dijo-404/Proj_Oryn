"""
SQLAlchemy async models for the Generation Service.

Schema: oryn_generation
Tables: generation_attempts, provider_attempts, cache_entries,
        inbox_messages, outbox_events
"""

from __future__ import annotations

from datetime import datetime
from sqlalchemy import (
    BigInteger,
    Boolean,
    Column,
    DateTime,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, mapped_column


class Base(DeclarativeBase):
    __table_args__ = {"schema": "oryn_generation"}


class GenerationAttempt(Base):
    __tablename__ = "generation_attempts"

    id = Column(String(36), primary_key=True)
    run_id = Column(String(36), nullable=False, index=True)
    step_id = Column(String(36), nullable=False, index=True)
    modality = Column(String(20), nullable=False)
    idempotency_key = Column(String(255), nullable=False)
    input_hash = Column(String(64), nullable=False)
    policy_version = Column(String(50), nullable=False)
    state = Column(String(30), nullable=False, default="STARTED")  # STARTED | COMPLETED | FAILED
    output_uri = Column(Text, nullable=True)
    output_sha256 = Column(String(64), nullable=True)
    output_size_bytes = Column(BigInteger, nullable=True)
    actual_cost_microusd = Column(BigInteger, nullable=False, default=0)
    error_code = Column(String(50), nullable=True)
    safe_error_message = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False)
    updated_at = Column(DateTime(timezone=True), nullable=False)

    __table_args__ = (
        UniqueConstraint("idempotency_key", name="uq_gen_attempt_idempotency_key"),
        {"schema": "oryn_generation"},
    )


class ProviderAttemptRow(Base):
    __tablename__ = "provider_attempts"

    id = Column(Integer, primary_key=True, autoincrement=True)
    generation_attempt_id = Column(String(36), nullable=False, index=True)
    sequence = Column(Integer, nullable=False)
    provider = Column(String(50), nullable=False)
    model = Column(String(100), nullable=False)
    status = Column(String(20), nullable=False)
    latency_ms = Column(Integer, nullable=True)
    estimated_cost_microusd = Column(BigInteger, nullable=True)
    actual_cost_microusd = Column(BigInteger, nullable=True)
    error_class = Column(String(30), nullable=True)
    fallback_from = Column(String(50), nullable=True)
    external_job_id_hash = Column(String(64), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False)

    __table_args__ = ({"schema": "oryn_generation"},)


class CacheEntry(Base):
    __tablename__ = "cache_entries"

    id = Column(Integer, primary_key=True, autoincrement=True)
    cache_key = Column(String(255), nullable=False, unique=True, index=True)
    artifact_uri = Column(Text, nullable=False)
    artifact_sha256 = Column(String(64), nullable=False)
    artifact_size_bytes = Column(BigInteger, nullable=False)
    artifact_media_type = Column(String(100), nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False)

    __table_args__ = ({"schema": "oryn_generation"},)


class InboxMessage(Base):
    __tablename__ = "inbox_messages"

    id = Column(Integer, primary_key=True, autoincrement=True)
    message_id = Column(String(36), nullable=False, unique=True)
    queue = Column(String(100), nullable=False)
    received_at = Column(DateTime(timezone=True), nullable=False)
    processed_at = Column(DateTime(timezone=True), nullable=True)

    __table_args__ = ({"schema": "oryn_generation"},)


class OutboxEvent(Base):
    __tablename__ = "outbox_events"

    event_id = Column(String(36), primary_key=True)
    exchange = Column(String(100), nullable=False, default="oryn.events")
    routing_key = Column(String(200), nullable=False)
    payload = Column(JSON, nullable=False)
    status = Column(String(20), nullable=False, default="PENDING")  # PENDING | SENT | FAILED
    created_at = Column(DateTime(timezone=True), nullable=False)
    sent_at = Column(DateTime(timezone=True), nullable=True)

    __table_args__ = ({"schema": "oryn_generation"},)
