"""Gift xaridi va uni avtomatik yuborish.

Pul xavfsizligi qoidalari:
- Pul hamma tekshiruv o'tgandan keyin, bitta UPDATE bilan yechiladi.
- Bitta so'rov (request_id) bir marta yechiladi va bir marta yuboriladi.
- Telegram aniq rad etsa, pul balansga qaytadi.
- Javob noma'lum bo'lsa qayta yuborilmaydi: botning Stars tarixidan
  tekshiriladi, shundan keyin yakunlanadi yoki pul qaytariladi.
- Yakuniy holatga faqat bir marta o'tiladi, shuning uchun pul ikki marta
  qaytarilmaydi.
"""

import asyncio
import logging
from datetime import timedelta

from aiogram.exceptions import (
    TelegramAPIError,
    TelegramBadRequest,
    TelegramForbiddenError,
    TelegramNotFound,
    TelegramRetryAfter,
    TelegramUnauthorizedError,
)
from aiogram.types import TransactionPartnerUser
from fastapi import HTTPException
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from . import wallet
from .config import get_settings
from .database import SessionLocal
from .models import GiftDelivery, Order, Transaction, User, utcnow


logger = logging.getLogger(__name__)
settings = get_settings()

# Telegram so'rovni bajarmagani aniq bo'lgan javoblar.
REJECTED = (
    TelegramBadRequest,
    TelegramForbiddenError,
    TelegramNotFound,
    TelegramRetryAfter,
    TelegramUnauthorizedError,
)

OPEN_STATES = ("sending", "unknown")

# Noma'lum holat shuncha vaqtdan keyin tekshiriladi.
RECONCILE_AFTER = timedelta(minutes=5)

# Server soati bilan Telegram soati orasidagi farq uchun zaxira.
CLOCK_MARGIN = timedelta(minutes=5)

_running: set[asyncio.Task] = set()


async def _notify(bot, chat_id: int, text: str) -> None:
    try:
        await bot.send_message(chat_id=chat_id, text=text)
    except Exception:
        logger.exception("Gift xabarnomasi yuborilmadi: chat=%s", chat_id)


async def _notify_admins(bot, text: str) -> None:
    for admin_id in settings.admins:
        await _notify(bot, admin_id, text)


# ==========================================
# QABUL QILUVCHI
# ==========================================

async def find_recipient(
    db: AsyncSession,
    bot,
    buyer_telegram_id: int,
    buyer_username: str | None,
    target: str,
) -> int | None:
    """Username egasining Telegram ID'si. Ishonch bo'lmasa None.

    Bazadagi username eskirgan bo'lishi mumkin, shuning uchun har bir
    nomzodning hozirgi username'i Telegramdan qayta so'raladi.
    """
    wanted = target.lower()

    # Xaridorning username'i hozirgina Telegram imzosi bilan tasdiqlangan.
    if (buyer_username or "").lower() == wanted:
        return buyer_telegram_id

    candidates = (await db.execute(
        select(User.telegram_id)
        .where(func.lower(User.username) == wanted)
        .limit(5)
    )).scalars().all()

    matches = []

    for telegram_id in candidates:
        try:
            chat = await bot.get_chat(telegram_id)
        except (TelegramBadRequest, TelegramForbiddenError, TelegramNotFound):
            continue

        if (chat.username or "").lower() == wanted:
            matches.append(telegram_id)

    return matches[0] if len(matches) == 1 else None


# ==========================================
# XARID
# ==========================================

async def _order_by_request(db: AsyncSession, request_key: str | None) -> Order | None:
    if not request_key:
        return None

    return (await db.execute(
        select(Order)
        .join(GiftDelivery, GiftDelivery.order_id == Order.id)
        .where(GiftDelivery.request_key == request_key)
    )).scalar_one_or_none()


async def purchase(
    db: AsyncSession,
    bot,
    user: User,
    *,
    gift: dict,
    target: str,
    request_id: str | None,
) -> Order:
    # rollback'dan keyin ORM obyektini o'qib bo'lmaydi, qiymatlarni hozir olamiz.
    user_id = user.id
    buyer_telegram_id = user.telegram_id
    buyer_username = user.username

    name = str(gift.get("name") or "Telegram Gift")
    price = int(gift.get("price_uzs", 0) or 0)
    gift_id = str(gift.get("telegram_id") or "").strip()
    request_key = f"{user_id}:{request_id}" if request_id else None

    previous = await _order_by_request(db, request_key)

    if previous is not None:
        return previous

    if price <= 0 or not gift_id:
        raise HTTPException(400, "Bu sovg‘a hali sotuvga tayyor emas.")

    # ---------- Pul yechishdan oldingi tekshiruvlar ----------
    try:
        recipient_id = await find_recipient(
            db, bot, buyer_telegram_id, buyer_username, target
        )

        if recipient_id is None:
            bot_name = (await bot.me()).username
            raise HTTPException(
                400,
                f"@{target} botga hali kirmagan. U @{bot_name} ga /start "
                "yozib, Marketni bir marta ochsin. Pul yechilmadi.",
            )

        available = await bot.get_available_gifts()
        telegram_gift = next(
            (item for item in available.gifts if item.id == gift_id),
            None,
        )

        if telegram_gift is None or telegram_gift.remaining_count == 0:
            await _notify_admins(
                bot,
                f"⚠️ «{name}» giftini Telegram bermayapti (ID: {gift_id}). "
                "Admin paneldagi Gift katalogini tekshiring.",
            )
            raise HTTPException(400, "Bu sovg‘a hozir mavjud emas. Pul yechilmadi.")

        balance = await bot.get_my_star_balance()

        if balance.amount < telegram_gift.star_count:
            await _notify_admins(
                bot,
                f"⚠️ Botda Stars yetmayapti: «{name}» uchun "
                f"{telegram_gift.star_count} kerak, balansda {balance.amount}. "
                "/topup buyrug‘i bilan to‘ldiring.",
            )
            raise HTTPException(
                503,
                "Sovg‘a vaqtincha mavjud emas. Pul yechilmadi.",
            )
    except TelegramAPIError as exc:
        logger.warning("Gift tekshiruvida Telegram xatosi: %s", exc)
        raise HTTPException(
            503,
            "Telegram javob bermadi. Pul yechilmadi, keyinroq urinib ko‘ring.",
        ) from exc

    # ---------- Pul yechish va buyurtma: bitta tranzaksiya ----------
    try:
        if await wallet.debit(db, user_id, price) is None:
            await db.rollback()

            # Parallel kelgan nusxa so'rov pulni yechib bo'lgan bo'lishi mumkin.
            previous = await _order_by_request(db, request_key)

            if previous is not None:
                return previous

            raise HTTPException(400, "Balansingizda mablag‘ yetarli emas.")

        order = Order(
            user_id=user_id,
            product="gift",
            target=target,
            quantity=1,
            amount_uzs=price,
            status="pending",
            note=f"Gift turi: {name}.",
        )
        db.add(order)
        await db.flush()

        db.add(GiftDelivery(
            order_id=order.id,
            request_key=request_key,
            recipient_telegram_id=recipient_id,
            gift_telegram_id=gift_id,
            star_count=telegram_gift.star_count,
            state="sending",
        ))
        db.add(Transaction(
            user_id=user_id,
            kind="gift_purchase",
            amount_uzs=price,
            status="completed",
            external_id=f"gift:{order.id}",
        ))
        await db.commit()
    except IntegrityError:
        await db.rollback()
        previous = await _order_by_request(db, request_key)

        if previous is not None:
            return previous

        raise

    # So'rov uzilib qolsa ham yuborish oxirigacha bajarilsin.
    task = asyncio.create_task(deliver(bot, order.id))
    _running.add(task)
    task.add_done_callback(_running.discard)
    await asyncio.shield(task)

    await db.refresh(order)
    return order


# ==========================================
# YUBORISH VA YAKUNLASH
# ==========================================

async def deliver(bot, order_id: int) -> None:
    async with SessionLocal() as db:
        delivery = await db.get(GiftDelivery, order_id)
        order = await db.get(Order, order_id)
        buyer = await db.get(User, order.user_id)

    extra = {}

    # Boshqa odamga yuborilsa, kimdan ekanini yozib qo'yamiz.
    if delivery.recipient_telegram_id != buyer.telegram_id and buyer.username:
        extra["text"] = f"@{buyer.username} dan sovg‘a 🎁"

    try:
        sent = await bot.send_gift(
            user_id=delivery.recipient_telegram_id,
            gift_id=delivery.gift_telegram_id,
            **extra,
        )
    except REJECTED as exc:
        await refund(bot, order_id, f"{type(exc).__name__}: {exc}")
    except Exception as exc:
        # Telegram sovg'ani qabul qilgan bo'lishi mumkin: qayta yubormaymiz.
        logger.exception("sendGift javobi noma'lum: order=%s", order_id)
        await _mark_unknown(order_id, f"{type(exc).__name__}: {exc}")
        await _notify_admins(
            bot,
            f"⏳ Gift #{order_id}: Telegram javobi noma’lum. 5 daqiqadan "
            "keyin o‘zi tekshiriladi, qo‘lda pul qaytarmang.",
        )
    else:
        if sent:
            await complete(bot, order_id)
        else:
            await refund(bot, order_id, "sendGift False qaytardi")


async def _close(db: AsyncSession, order_id: int, state: str, **values) -> bool:
    """Faqat ochiq holatdan yakuniy holatga. Ikkinchi chaqiruv False oladi."""
    result = await db.execute(
        update(GiftDelivery)
        .where(
            GiftDelivery.order_id == order_id,
            GiftDelivery.state.in_(OPEN_STATES),
        )
        .values(state=state, **values)
        .returning(GiftDelivery.order_id)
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

        order = await db.get(Order, order_id)
        order.status = "completed"
        buyer = await db.get(User, order.user_id)
        await db.commit()

    await _notify(
        bot,
        buyer.telegram_id,
        f"🎁 Buyurtma #{order_id}: sovg‘a @{order.target} ga yuborildi.",
    )


async def refund(bot, order_id: int, reason: str) -> None:
    async with SessionLocal() as db:
        if not await _close(db, order_id, "refunded", error=reason[:1000]):
            return

        order = await db.get(Order, order_id)
        order.status = "cancelled"
        await wallet.credit(db, order.user_id, order.amount_uzs)
        db.add(Transaction(
            user_id=order.user_id,
            kind="gift_refund",
            amount_uzs=order.amount_uzs,
            status="completed",
            external_id=f"refund:{order_id}",
        ))
        buyer = await db.get(User, order.user_id)
        await db.commit()

    await _notify(
        bot,
        buyer.telegram_id,
        f"❌ Buyurtma #{order_id}: sovg‘a yuborilmadi. "
        f"{order.amount_uzs:,} so‘m balansingizga qaytarildi.",
    )
    await _notify_admins(
        bot,
        f"⚠️ Gift #{order_id} yuborilmadi, pul qaytarildi.\n"
        f"Sabab: {reason[:500]}",
    )


# ==========================================
# NOMA'LUM HOLATLARNI TEKSHIRISH
# ==========================================

async def _sent_gifts(bot) -> list[tuple]:
    """Bot yuborgan giftlar: (tranzaksiya ID, oluvchi, gift ID, vaqt)."""
    sent = []
    offset = 0

    while True:
        page = (await bot.get_star_transactions(offset=offset, limit=100)).transactions

        for item in page:
            receiver = item.receiver

            if isinstance(receiver, TransactionPartnerUser) and receiver.gift:
                sent.append((item.id, receiver.user.id, receiver.gift.id, item.date))

        if len(page) < 100:
            return sent

        offset += len(page)


async def reconcile(bot) -> None:
    async with SessionLocal() as db:
        stuck = (await db.execute(
            select(GiftDelivery)
            .where(
                GiftDelivery.state.in_(OPEN_STATES),
                GiftDelivery.created_at <= utcnow() - RECONCILE_AFTER,
            )
            .order_by(GiftDelivery.created_at, GiftDelivery.order_id)
        )).scalars().all()

    if not stuck:
        return

    # Tarixni olib bo'lmasa xato yuqoriga chiqadi va hech narsa o'zgarmaydi.
    sent = await _sent_gifts(bot)

    for item in stuck:
        async with SessionLocal() as db:
            same = (await db.execute(
                select(GiftDelivery).where(
                    GiftDelivery.recipient_telegram_id == item.recipient_telegram_id,
                    GiftDelivery.gift_telegram_id == item.gift_telegram_id,
                )
            )).scalars().all()

        # Solishtirish oynasi chegarasi hech bir yuborishning yoniga tushmasin.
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
            and entry[2] == item.gift_telegram_id
            and entry[3] >= since
        ]

        if len(found) > len(delivered):
            transaction_id = next(
                entry[0] for entry in found if entry[0] not in claimed
            )
            await complete(bot, item.order_id, transaction_id)
        else:
            await refund(bot, item.order_id, "Telegram tarixida yuborilgani topilmadi")


async def reconcile_forever(bot, every_seconds: int = 60) -> None:
    while True:
        try:
            await reconcile(bot)
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("Giftlarni qayta tekshirishda xato.")

        await asyncio.sleep(every_seconds)
