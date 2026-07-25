"""Opaque random reviewer sessions stored only as keyed hashes."""

import hashlib
import hmac
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from oryn_platform.ids import new_ulid
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from oryn_edge.persistence import ReviewerSession, User
from oryn_edge.services.errors import EdgeError


@dataclass(frozen=True, slots=True)
class SessionTokens:
    session: str
    csrf: str


class SessionManager:
    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        secret: str,
        ttl_seconds: int,
        reviewers: frozenset[str],
    ) -> None:
        self.session_factory = session_factory
        self.secret = secret.encode()
        self.ttl_seconds = ttl_seconds
        self.reviewers = reviewers

    def _hash(self, value: str) -> str:
        return hmac.new(self.secret, value.encode(), hashlib.sha256).hexdigest()

    async def create(self, github_user_id: int, login: str) -> SessionTokens:
        normalized_login = login.lower()
        if normalized_login not in self.reviewers and str(github_user_id) not in self.reviewers:
            raise EdgeError("FORBIDDEN", "The GitHub user is not an allowlisted reviewer.", 403)
        token = secrets.token_urlsafe(32)
        csrf = secrets.token_urlsafe(32)
        async with self.session_factory() as session, session.begin():
            user = await session.scalar(select(User).where(User.github_user_id == github_user_id))
            if user is None:
                user = User(
                    id=new_ulid(),
                    github_user_id=github_user_id,
                    login=normalized_login,
                    role="reviewer",
                    active=True,
                )
                session.add(user)
                await session.flush()
            else:
                user.login = normalized_login
                user.active = True
            session.add(
                ReviewerSession(
                    id=new_ulid(),
                    user_id=user.id,
                    token_hash=self._hash(token),
                    csrf_token_hash=self._hash(csrf),
                    expires_at=datetime.now(UTC) + timedelta(seconds=self.ttl_seconds),
                )
            )
        return SessionTokens(session=token, csrf=csrf)

    async def authenticate(
        self,
        token: str | None,
        *,
        csrf: str | None = None,
        require_csrf: bool = False,
    ) -> User:
        if token is None:
            raise EdgeError("UNAUTHENTICATED", "Reviewer authentication is required.", 401)
        async with self.session_factory() as session:
            stored = await session.scalar(
                select(ReviewerSession).where(ReviewerSession.token_hash == self._hash(token))
            )
            if stored is None or stored.revoked_at is not None:
                raise EdgeError("UNAUTHENTICATED", "The reviewer session is invalid.", 401)
            expires_at = stored.expires_at
            if expires_at.tzinfo is None:
                expires_at = expires_at.replace(tzinfo=UTC)
            if expires_at <= datetime.now(UTC):
                raise EdgeError("UNAUTHENTICATED", "The reviewer session expired.", 401)
            if require_csrf and (
                csrf is None or not hmac.compare_digest(stored.csrf_token_hash, self._hash(csrf))
            ):
                raise EdgeError("INVALID_CSRF", "The CSRF token is missing or invalid.", 403)
            user = await session.get(User, stored.user_id)
            if user is None or not user.active:
                raise EdgeError("FORBIDDEN", "The reviewer account is inactive.", 403)
            return user

    async def revoke(self, token: str | None, csrf: str | None) -> None:
        user = await self.authenticate(token, csrf=csrf, require_csrf=True)
        async with self.session_factory() as session, session.begin():
            stored = await session.scalar(
                select(ReviewerSession).where(
                    ReviewerSession.token_hash == self._hash(token or ""),
                    ReviewerSession.user_id == user.id,
                )
            )
            if stored is not None:
                stored.revoked_at = datetime.now(UTC)
