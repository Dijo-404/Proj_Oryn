"""Service-local SQLAlchemy inbox mixin and atomic duplicate claim."""

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import DateTime, String
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Mapped, mapped_column


class InboxMixin:
    message_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    processed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)
    )


async def claim_message(session: AsyncSession, model: type[Any], message_id: str) -> bool:
    """Claim a message in the caller's transaction.

    A nested savepoint keeps a concurrent uniqueness conflict from rolling back
    the caller's domain transaction.
    """

    try:
        async with session.begin_nested():
            session.add(model(message_id=message_id))
            await session.flush()
    except IntegrityError:
        return False
    return True
