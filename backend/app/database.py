import logging

from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import IntegrityError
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
logger = logging.getLogger(__name__)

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

        # Gift avtomatlashtirish uchun idempotent migratsiya.
        # Eski buyurtmalar va ma'lumotlar o'chirilmaydi.
        order_columns = [
            "gift_telegram_id VARCHAR(128)",
            "recipient_telegram_id BIGINT",
            "amount_stars INTEGER",
            "payment_payload VARCHAR(128)",
            "payment_charge_id VARCHAR(128)",
            "recipient_token_hash VARCHAR(64)",
            "delivery_status VARCHAR(24) NOT NULL DEFAULT 'not_applicable'",
            "delivery_error TEXT",
            "paid_at TIMESTAMPTZ",
            "delivered_at TIMESTAMPTZ",
        ]

        for column in order_columns:
            await connection.execute(
                text(
                    "ALTER TABLE orders ADD COLUMN IF NOT EXISTS "
                    + column
                )
            )

        await connection.execute(
            text(
                "CREATE UNIQUE INDEX IF NOT EXISTS "
                "ux_orders_payment_payload "
                "ON orders (payment_payload) "
                "WHERE payment_payload IS NOT NULL"
            )
        )

        await connection.execute(
            text(
                "CREATE UNIQUE INDEX IF NOT EXISTS "
                "ux_orders_payment_charge_id "
                "ON orders (payment_charge_id) "
                "WHERE payment_charge_id IS NOT NULL"
            )
        )

        await connection.execute(
            text(
                "CREATE UNIQUE INDEX IF NOT EXISTS "
                "ux_orders_recipient_token_hash "
                "ON orders (recipient_token_hash) "
                "WHERE recipient_token_hash IS NOT NULL"
            )
        )

    # Bitta to'lov ikki marta yozilmasin (external_id bo'sh bo'lishi mumkin).
    # create_all mavjud jadvalni o'zgartirmaydi, shuning uchun alohida.
    try:
        async with engine.begin() as connection:
            await connection.execute(
                text("SELECT pg_advisory_xact_lock(727274)")
            )
            await connection.execute(
                text(
                    "CREATE UNIQUE INDEX IF NOT EXISTS ux_transactions_external_id "
                    "ON transactions (external_id)"
                )
            )
    except IntegrityError:
        logger.warning(
            "transactions jadvalida takrorlangan external_id bor, "
            "unikal indeks yaratilmadi."
        )


async def close_db() -> None:
    await engine.dispose()
