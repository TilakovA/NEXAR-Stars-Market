"""3, 6 va 12 oylik Premium'ni bot Stars balansidan avtomatik yuborish.

Qoidalar:
- Buyurtma puli oldin balansdan yechiladi (premium_payments.purchase).
- Avto yuborib bo'lmasa (Stars yetmaydi, qabul qiluvchi topilmadi, Telegram
  rad etdi) buyurtma o'zi qo'lda rejimga o'tadi: admin olib beradi yoki
  bekor qilib pulni qaytaradi.
- Telegram javobi noma'lum bo'lsa qayta yuborilmaydi va admin ham
  o'zgartira olmaydi: botning Stars tarixidan tekshiriladi.
- 1 oylik Premium doim qo'lda (Bot API'da bunday tarif yo'q).
"""

import asyncio
import logging

from aiogram.exceptions import TelegramAPIError
from aiogram.types import TransactionPartnerUser
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from .database import SessionLocal
from .gifts import (
    CLOCK_MARGIN,
    RECONCILE_AFTER,
    REJECTED,
    _notify,
    _notify_admins,
    find_recipient,
)
from .models import Order, PremiumDelivery, User, utcnow


logger = logging.getLogger(__name__)

# Telegram belgilagan narxlar (giftPremiumSubscription).
STAR_COSTS = {3: 1000, 6: 1500, 12: 2500}

OPEN_STATES = ("sending", "unknown")

_running: set[asyncio.Task] = set()


async def plan(
    db: AsyncSession,
    bot,
    user: User,
    target: str,
    months: int,
) -> tuple[int | None, str | None]:
    """(qabul qiluvchi ID, None) yoki (None, qo'lda bajarish sababi)."""
    if months not in STAR_COSTS:
        return None, None

    cost = STAR_COSTS[months]

    try:
        recipient_id = await find_recipient(
            db, bot, user.telegram_id, user.username, target
        )

        if recipient_id is None:
            return None, f"@{target} botga kirmagan, avto yuborib bo‘lmaydi."

        balance = await bot.get_my_star_balance()
    except TelegramAPIError as exc:
        logger.warning("Premium tekshiruvida Telegram xatosi: %s", exc)
        return None, "Telegram javob bermadi, avto yuborilmadi."

    if balance.amount < cost:
        return None, (
            f"Botda Stars yetmaydi: {cost} kerak, balansda {balance.amount}."
        )

    return recipient_id, None


async def is_open(db: AsyncSession, order_id: int) -> bool:
    """Avto yuborish hali yakunlanmagan: bu paytda holatni o'zgartirib bo'lmaydi."""
    return await _state(db, order_id) in OPEN_STATES


async def is_delivered(db: AsyncSession, order_id: int) -> bool:
    return await _state(db, order_id) == "delivered"


async def _state(db: AsyncSession, order_id: int) -> str | None:
    return (await db.execute(
        select(PremiumDelivery.state).where(PremiumDelivery.order_id == order_id)
    )).scalar_one_or_none()


def open_order_ids():
    """So'rov ichida ishlatish uchun: avto yuborilayotgan buyurtmalar."""
    return select(PremiumDelivery.order_id).where(
        PremiumDelivery.state.in_(OPEN_STATES)
    )


# ==========================================
# YUBORISH VA YAKUNLASH
# ==========================================

async def run(bot, order_id: int) -> None:
    # So'rov uzilib qolsa ham yuborish oxirigacha bajarilsin.
    task = asyncio.create_task(deliver(bot, order_id))
    _running.add(task)
    task.add_done_callback(_running.discard)
    await asyncio.shield(task)


async def deliver(bot, order_id: int) -> None:
    async with SessionLocal() as db:
        delivery = await db.get(PremiumDelivery, order_id)

    try:
        sent = await bot.gift_premium_subscription(
            user_id=delivery.recipient_telegram_id,
            month_count=delivery.months,
            star_count=delivery.star_count,
        )
    except REJECTED as exc:
        await to_manual(bot, order_id, f"Telegram rad etdi: {exc}")
    except Exception as exc:
        # Telegram qabul qilgan bo'lishi mumkin: qayta yubormaymiz.
        logger.exception("giftPremiumSubscription javobi noma'lum: order=%s", order_id)
        await _mark_unknown(order_id, f"{type(exc).__name__}: {exc}")
        await _notify_admins(
            bot,
            f"⏳ Premium #{order_id}: Telegram javobi noma’lum. 5 daqiqadan "
            "keyin o‘zi tekshiriladi, qo‘lda olib bermang.",
        )
    else:
        if sent:
            await complete(bot, order_id)
        else:
            await to_manual(bot, order_id, "Telegram False qaytardi.")


async def _close(db: AsyncSession, order_id: int, state: str, **values) -> bool:
    """Faqat ochiq holatdan. Ikkinchi chaqiruv False oladi."""
    result = await db.execute(
        update(PremiumDelivery)
        .where(
            PremiumDelivery.order_id == order_id,
            PremiumDelivery.state.in_(OPEN_STATES),
        )
        .values(state=state, **values)
        .returning(PremiumDelivery.order_id)
        .execution_options(synchronize_session=False)
    )
    return result.scalar_one_or_none() is not None


async def _mark_unknown(order_id: int, reason: str) -> None:
    async with SessionLocal() as db:
        await _close(db, order_id, "unknown", error=reason[:1000])
        await db.commit()


async def complete(bot, order_id: int, transaction_id: str | None = None) -> None:
    async with SessionLocal() as db:
        if not await _close(
            db, order_id, "delivered",
            star_transaction_id=transaction_id, error=None,
        ):
            return

        delivery = await db.get(PremiumDelivery, order_id)
        order = await db.get(Order, order_id)
        order.status = "completed"
        buyer = await db.get(User, order.user_id)
        await db.commit()

    await _notify(
        bot,
        buyer.telegram_id,
        f"🌟 Buyurtma #{order_id}: {delivery.months} oylik Telegram Premium "
        f"@{order.target} ga yuborildi.",
    )
    await _notify_admins(
        bot,
        f"✅ Premium #{order_id} avto yuborildi: {delivery.months} oy, "
        f"@{order.target}, {delivery.star_count} Stars, "
        f"{order.amount_uzs:,} so‘m.",
    )


async def to_manual(bot, order_id: int, reason: str) -> None:
    """Pul yechilganicha qoladi, buyurtma admin ixtiyoriga o'tadi."""
    async with SessionLocal() as db:
        if not await _close(db, order_id, "manual", error=reason[:1000]):
            return

        delivery = await db.get(PremiumDelivery, order_id)
        order = await db.get(Order, order_id)
        buyer = await db.get(User, order.user_id)
        await db.commit()

    from .bot import notify_manual_premium_order

    await notify_manual_premium_order(
        order=order,
        customer_telegram_id=buyer.telegram_id,
        customer_username=buyer.username,
        customer_name=buyer.first_name,
        months=delivery.months,
        reason=reason[:300],
    )


# ==========================================
# NOMA'LUM HOLATLARNI TEKSHIRISH
# ==========================================

async def _sent_subscriptions(bot) -> list[tuple]:
    """Bot yuborgan Premium'lar: (tranzaksiya ID, oluvchi, oy, vaqt)."""
    sent = []
    offset = 0

    while True:
        page = (await bot.get_star_transactions(offset=offset, limit=100)).transactions

        for item in page:
            receiver = item.receiver

            if (
                isinstance(receiver, TransactionPartnerUser)
                and receiver.premium_subscription_duration
            ):
                sent.append((
                    item.id,
                    receiver.user.id,
                    receiver.premium_subscription_duration,
                    item.date,
                ))

        if len(page) < 100:
            return sent

        offset += len(page)


async def reconcile(bot) -> None:
    async with SessionLocal() as db:
        stuck = (await db.execute(
            select(PremiumDelivery)
            .where(
                PremiumDelivery.state.in_(OPEN_STATES),
                PremiumDelivery.created_at <= utcnow() - RECONCILE_AFTER,
            )
            .order_by(PremiumDelivery.created_at, PremiumDelivery.order_id)
        )).scalars().all()

    if not stuck:
        return

    # Tarixni olib bo'lmasa xato yuqoriga chiqadi va hech narsa o'zgarmaydi.
    sent = await _sent_subscriptions(bot)

    for item in stuck:
        async with SessionLocal() as db:
            same = (await db.execute(
                select(PremiumDelivery).where(
                    PremiumDelivery.recipient_telegram_id == item.recipient_telegram_id,
                    PremiumDelivery.months == item.months,
                )
            )).scalars().all()

        since = item.created_at - CLOCK_MARGIN

        for other in sorted(same, key=lambda row: row.created_at, reverse=True):
            if since - 2 * CLOCK_MARGIN <= other.created_at < since + CLOCK_MARGIN:
                since = other.created_at - CLOCK_MARGIN

        delivered = [
            row for row in same
            if row.state == "delivered" and row.created_at >= since
        ]
        claimed = {row.star_transaction_id for row in delivered}
        found = [
            entry for entry in sent
            if entry[1] == item.recipient_telegram_id
            and entry[2] == item.months
            and entry[3] >= since
        ]

        if len(found) > len(delivered):
            transaction_id = next(
                entry[0] for entry in found if entry[0] not in claimed
            )
            await complete(bot, item.order_id, transaction_id)
        else:
            await to_manual(
                bot, item.order_id, "Telegram tarixida yuborilgani topilmadi."
            )


async def reconcile_forever(bot, every_seconds: int = 60) -> None:
    while True:
        try:
            await reconcile(bot)
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("Premium'ni qayta tekshirishda xato.")

        await asyncio.sleep(every_seconds)
