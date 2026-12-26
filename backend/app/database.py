
from sqlalchemy import text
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

# PostgreSQL async ulanishi
database_url = settings.database_url

if database_url.startswith("postgresql://"):
    database_url = database_url.replace(
        "postgresql://",
        "postgresql+asyncpg://",
        1,
    )

engine = create_async_engine(
    database_url,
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
    # Modellarni import qilib, barcha jadvallarni ro'yxatdan o'tkazamiz.
    from . import models  # noqa: F401

    async with engine.begin() as connection:
        # Bir vaqtda jadval yaratish jarayonini himoyalash.
        await connection.execute(
            text("SELECT pg_advisory_xact_lock(727274)")
        )

        await connection.run_sync(Base.metadata.create_all)


async def close_db() -> None:
    await engine.dispose()
