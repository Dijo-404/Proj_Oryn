"""Async SQLAlchemy setup isolated to the Workflow database role."""

from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)


def create_session_factory(
    database_url: str, *, echo: bool = False
) -> tuple[AsyncEngine, async_sessionmaker[AsyncSession]]:
    connect_args = (
        {"server_settings": {"search_path": "oryn_workflow"}}
        if database_url.startswith("postgresql")
        else {}
    )
    engine = create_async_engine(
        database_url,
        echo=echo,
        pool_pre_ping=True,
        connect_args=connect_args,
    )
    return engine, async_sessionmaker(engine, expire_on_commit=False)
