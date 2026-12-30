"""Balans bilan ishlash.

Balans faqat shu ikki funksiya orqali o'zgaradi. Har biri bazada bitta
UPDATE, shuning uchun bir vaqtdagi so'rovlar hisobni adashtirmaydi va
balans manfiy bo'lib qolmaydi. commit chaqiruvchi tomonda qilinadi.
"""

from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from .models import User


async def debit(db: AsyncSession, user_id: int, amount: int) -> int | None:
    """Balans yetsa yechib yangi balansni qaytaradi, yetmasa None."""
    if amount <= 0:
        raise ValueError("Summa musbat bo'lishi kerak.")

    result = await db.execute(
        update(User)
        .where(User.id == user_id, User.balance_uzs >= amount)
        .values(balance_uzs=User.balance_uzs - amount)
        .returning(User.balance_uzs)
        .execution_options(synchronize_session=False)
    )
    return result.scalar_one_or_none()


async def credit(db: AsyncSession, user_id: int, amount: int) -> int | None:
    """Balansga qo'shib yangi balansni qaytaradi, user topilmasa None."""
    if amount <= 0:
        raise ValueError("Summa musbat bo'lishi kerak.")

    result = await db.execute(
        update(User)
        .where(User.id == user_id)
        .values(balance_uzs=User.balance_uzs + amount)
        .returning(User.balance_uzs)
        .execution_options(synchronize_session=False)
    )
    return result.scalar_one_or_none()
