"""GitHub OAuth login/callback/logout with state, allowlist, and CSRF."""

from typing import Annotated, Protocol
from urllib.parse import urlencode

from fastapi import APIRouter, Header, Query, Request, Response
from fastapi.responses import RedirectResponse

from oryn_edge.auth.sessions import SessionManager
from oryn_edge.auth.state import OAuthStateCodec
from oryn_edge.config import EdgeSettings
from oryn_edge.services.errors import EdgeError


class OAuthClient(Protocol):
    async def exchange_code(self, code: str) -> str: ...

    async def current_user(self, access_token: str) -> tuple[int, str]: ...


router = APIRouter(prefix="/auth", tags=["auth"])


@router.get("/github/login")
async def login(request: Request) -> RedirectResponse:
    settings: EdgeSettings = request.app.state.settings
    codec: OAuthStateCodec = request.app.state.oauth_state
    state, cookie = codec.create()
    query = urlencode(
        {
            "client_id": settings.github_oauth_client_id,
            "redirect_uri": settings.github_oauth_redirect_uri,
            "scope": "read:user",
            "state": state,
        }
    )
    response = RedirectResponse(
        f"https://github.com/login/oauth/authorize?{query}", status_code=302
    )
    response.set_cookie(
        "oryn_oauth_state",
        cookie,
        max_age=settings.oauth_state_ttl_seconds,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        path="/auth/github/callback",
    )
    return response


@router.get("/github/callback")
async def callback(
    request: Request,
    code: Annotated[str, Query(min_length=1)],
    state: Annotated[str, Query(min_length=1)],
) -> RedirectResponse:
    settings: EdgeSettings = request.app.state.settings
    codec: OAuthStateCodec = request.app.state.oauth_state
    if not codec.verify(state, request.cookies.get("oryn_oauth_state")):
        raise EdgeError("INVALID_OAUTH_STATE", "The OAuth state is missing or invalid.", 403)
    oauth: OAuthClient = request.app.state.oauth
    access_token = await oauth.exchange_code(code)
    github_user_id, login_name = await oauth.current_user(access_token)
    manager: SessionManager = request.app.state.sessions
    tokens = await manager.create(github_user_id, login_name)
    response = RedirectResponse("/runs", status_code=302)
    response.delete_cookie("oryn_oauth_state", path="/auth/github/callback")
    response.set_cookie(
        "oryn_session",
        tokens.session,
        max_age=settings.session_ttl_seconds,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        path="/",
    )
    response.set_cookie(
        "oryn_csrf",
        tokens.csrf,
        max_age=settings.session_ttl_seconds,
        httponly=False,
        secure=settings.cookie_secure,
        samesite="lax",
        path="/",
    )
    return response


@router.post("/logout", status_code=204)
async def logout(
    request: Request,
    csrf_token: Annotated[str | None, Header(alias="X-CSRF-Token")] = None,
) -> Response:
    manager: SessionManager = request.app.state.sessions
    await manager.revoke(request.cookies.get("oryn_session"), csrf_token)
    response = Response(status_code=204)
    response.delete_cookie("oryn_session", path="/")
    response.delete_cookie("oryn_csrf", path="/")
    return response
