"""Reviewer and CSRF dependencies resolved from opaque session cookies."""

from typing import Annotated

from fastapi import Header, Request

from oryn_edge.auth.sessions import SessionManager
from oryn_edge.persistence import User


async def current_reviewer(request: Request) -> User:
    manager: SessionManager = request.app.state.sessions
    return await manager.authenticate(request.cookies.get("oryn_session"))


async def csrf_reviewer(
    request: Request,
    csrf_token: Annotated[str | None, Header(alias="X-CSRF-Token")] = None,
) -> User:
    manager: SessionManager = request.app.state.sessions
    return await manager.authenticate(
        request.cookies.get("oryn_session"),
        csrf=csrf_token,
        require_csrf=True,
    )
