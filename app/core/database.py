"""Async SQLAlchemy engine, session factory, and declarative base."""

from collections.abc import AsyncGenerator

from typing import Any

from sqlalchemy.ext.asyncio import (

    AsyncEngine,

    AsyncSession,

    async_sessionmaker,

    create_async_engine,

)

from sqlalchemy.orm import DeclarativeBase

from app.core.config import get_settings

class Base(DeclarativeBase):

    """Base class for all ORM models."""

def _build_engine_kwargs(database_url: str) -> dict[str, Any]:

    settings = get_settings()

    kwargs: dict[str, Any] = {

        "echo": settings.db_echo,

        "future": True,

    }

    if not database_url.startswith("sqlite"):

        kwargs["pool_size"] = settings.db_pool_size

        kwargs["max_overflow"] = settings.db_max_overflow

        kwargs["pool_pre_ping"] = True

    return kwargs

_settings = get_settings()

engine: AsyncEngine = create_async_engine(

    _settings.database_url,

    **_build_engine_kwargs(_settings.database_url),

)

AsyncSessionLocal = async_sessionmaker(

    bind=engine,

    class_=AsyncSession,

    expire_on_commit=False,

    autoflush=False,

)

async def get_db() -> AsyncGenerator[AsyncSession, None]:

    """FastAPI dependency yielding an async database session."""

    async with AsyncSessionLocal() as session:

        try:

            yield session

        except Exception:

            await session.rollback()

            raise

async def init_db() -> None:

    """Create database tables if they do not yet exist."""

    import app.models.payment

    async with engine.begin() as conn:

        await conn.run_sync(Base.metadata.create_all)
