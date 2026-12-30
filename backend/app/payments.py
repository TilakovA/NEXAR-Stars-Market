"""Balansni to'ldirish. To'lov tizimi hali ulanmagan.

Ulash tartibi:
1. PaymentProvider'ni yozing (create_payment to'lov sahifasi manzilini
   qaytaradi) va uni PROVIDER'ga bering.
2. Provayderning webhook manzilida AVVAL imzoni tekshiring, keyin
   confirm_topup() chaqiring.

confirm_topup ataylab HTTP manzilga chiqarilmagan: balansni faqat imzosi
tekshirilgan provayder xabari oshirishi mumkin.
"""

from typing import Protocol

from sqlalchemy import update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from . import wallet
from .models import Topup, Transaction, utcnow


class PaymentProvider(Protocol):
    name: str

    async def create_payment(self, topup: Topup) -> str:
        """To'lov sahifasining https manzilini qaytaradi."""
        ...


PROVIDER: PaymentProvider | None = None


async def start_topup(db: AsyncSession, user_id: int, amount_uzs: int) -> dict:
    if PROVIDER is None:
        return {"available": False, "payment_url": None}

    topup = Topup(
        user_id=user_id,
        amount_uzs=amount_uzs,
        status="pending",
        provider=PROVIDER.name,
    )
    db.add(topup)
    await db.commit()

    return {
        "available": True,
        "topup_id": topup.id,
        "payment_url": await PROVIDER.create_payment(topup),
    }


async def confirm_topup(
    db: AsyncSession,
    *,
    topup_id: int,
    provider: str,
    external_id: str,
    amount_uzs: int,
) -> bool:
    """Tasdiqlangan to'lovni bir marta balansga qo'shadi.

    Summa yoki provayder mos kelmasa, yoki to'lov avval hisoblangan bo'lsa,
    False qaytaradi va balans o'zgarmaydi.
    """
    if not external_id:
        return False

    try:
        result = await db.execute(
            update(Topup)
            .where(
                Topup.id == topup_id,
                Topup.provider == provider,
                Topup.amount_uzs == amount_uzs,
                Topup.status == "pending",
            )
            .values(status="paid", external_id=external_id, paid_at=utcnow())
            .returning(Topup.user_id)
            .execution_options(synchronize_session=False)
        )
        user_id = result.scalar_one_or_none()

        if user_id is None or await wallet.credit(db, user_id, amount_uzs) is None:
            await db.rollback()
            return False

        db.add(Transaction(
            user_id=user_id,
            kind="topup",
            amount_uzs=amount_uzs,
            status="completed",
            external_id=f"topup:{provider}:{external_id}",
        ))
        await db.commit()
    except IntegrityError:
        await db.rollback()
        return False

    return True
