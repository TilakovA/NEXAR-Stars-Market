from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase

from .config import get_settings


class Base(DeclarativeBase):
    pass


settings = get_settings()

# Neon PostgreSQL manzilini asyncpg uchun tayyorlash
database_url = settings.database_url

if database_url.startswith("postgresql://"):
    database_url = database_url.replace(
        "postgresql://",
        "postgresql+asyncpg://",
        1,
    )

url = make_url(database_url)

# asyncpg qo'llamaydigan Neon parametrlarini olib tashlash
url = url.difference_update_query(
    ["sslmode", "channel_binding"]
)

# SSL himoyasini saqlagan holda ulanish
engine = create_async_engine(
    url,
    pool_pre_ping=True,
    connect_args={
        "ssl": True,
    },
)

SessionLocal = async_sessionmaker(
    bind=engine,
    expire_on_commit=False,
    class_=AsyncSession,
)


async def get_db():
    async with SessionLocal() as session:
        yield session


async def init_db() -> None:
    from . import models  # noqa: F401

    async with engine.begin() as connection:
        await connection.execute(
            text("SELECT pg_advisory_xact_lock(727274)")
        )

        await connection.run_sync(
            Base.metadata.create_all
        )


async def close_db() -> None:
    await engine.dispose()
