from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase
from .config import get_settings


class Base(DeclarativeBase):
    pass


settings = get_settings()
engine = create_async_engine(settings.database_url, pool_pre_ping=True)
SessionLocal = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)


async def get_db():
    async with SessionLocal() as session:
        yield session


async def init_db() -> None:
    # Import models before create_all so SQLAlchemy registers every table.
    from . import models  # noqa: F401
    async with engine.begin() as connection:
        # API va bot bir vaqtda ishga tushadi: jadvallar navbat bilan yaratilishi uchun qulf.
        await connection.execute(text("SELECT pg_advisory_xact_lock(727274)"))
        await connection.run_sync(Base.metadata.create_all)
