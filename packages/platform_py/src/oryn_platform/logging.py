"""
Structured logging with trace propagation for Oryn services.

Uses structlog with JSON output in production and pretty output in development.
"""

from __future__ import annotations

import logging
import os
import sys
from typing import Any

import structlog


def configure_logging(service_name: str, level: str = "INFO") -> None:
    """
    Configure structlog with JSON output and W3C traceparent propagation.

    Call once at service startup before any log calls.
    """
    shared_processors: list[Any] = [
        structlog.contextvars.merge_contextvars,
        structlog.stdlib.add_logger_name,
        structlog.stdlib.add_log_level,
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.processors.StackInfoRenderer(),
        _add_service_name(service_name),
    ]

    is_dev = os.environ.get("ORYN_ENV", "production").lower() in ("dev", "development", "local")

    if is_dev:
        renderer: Any = structlog.dev.ConsoleRenderer()
    else:
        renderer = structlog.processors.JSONRenderer()

    structlog.configure(
        processors=[
            *shared_processors,
            structlog.stdlib.ProcessorFormatter.wrap_for_formatter,
        ],
        wrapper_class=structlog.make_filtering_bound_logger(
            logging.getLevelName(level.upper())
        ),
        context_class=dict,
        logger_factory=structlog.stdlib.LoggerFactory(),
        cache_logger_on_first_use=True,
    )

    formatter = structlog.stdlib.ProcessorFormatter(
        foreign_pre_chain=shared_processors,
        processors=[
            structlog.stdlib.ProcessorFormatter.remove_processors_meta,
            renderer,
        ],
    )

    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(formatter)
    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(level.upper())


def _add_service_name(service_name: str):
    """Processor that injects service name into every log record."""

    def processor(logger: Any, method: str, event_dict: dict[str, Any]) -> dict[str, Any]:
        event_dict["service"] = service_name
        return event_dict

    return processor


def get_logger(name: str | None = None) -> structlog.BoundLogger:
    """Return a bound structlog logger."""
    return structlog.get_logger(name)


def bind_trace(traceparent: str | None, correlation_id: str | None = None) -> None:
    """Bind W3C traceparent and correlation_id to the structlog context."""
    ctx: dict[str, Any] = {}
    if traceparent:
        ctx["traceparent"] = traceparent
    if correlation_id:
        ctx["correlation_id"] = correlation_id
    if ctx:
        structlog.contextvars.bind_contextvars(**ctx)


def clear_trace() -> None:
    """Clear trace context variables (call at end of each message handler)."""
    structlog.contextvars.clear_contextvars()
