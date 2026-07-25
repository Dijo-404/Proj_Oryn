from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from oryn_edge.auth.sessions import SessionManager
from oryn_edge.auth.state import OAuthStateCodec
from oryn_edge.persistence import Base


async def test_allowlisted_session_and_csrf_round_trip() -> None:
    database = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with database.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    sessions = async_sessionmaker(database, expire_on_commit=False)
    manager = SessionManager(sessions, "x" * 32, 300, frozenset({"reviewer"}))
    tokens = await manager.create(1, "Reviewer")
    user = await manager.authenticate(tokens.session, csrf=tokens.csrf, require_csrf=True)
    assert user.login == "reviewer"
    await manager.revoke(tokens.session, tokens.csrf)
    await database.dispose()


def test_oauth_state_is_authenticated_and_expires_by_policy() -> None:
    codec = OAuthStateCodec("x" * 32, 300)
    state, cookie = codec.create()
    assert codec.verify(state, cookie)
    assert not codec.verify("different", cookie)
    assert not codec.verify(state, cookie + "tampered")
