"""
NEXAR Stars Market — xavfsiz Telegram Gift avtomatlashtirish.

Muhim:
- Faqat Telegram tasdiqlagan successful_payment'dan keyin yetkaziladi.
- Recipient faqat bir martalik token orqali bog'lanadi.
- sendGift noaniq xato qaytarsa, avtomatik qayta yuborilmaydi.
"""

import hashlib
import secrets
from datetime import datetime, timezone

from aiogram.types import LabeledPrice
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError

from .models import Order, User


def create_recipient_token() -> tuple[str, str]:
    """Bir martalik token va DB uchun uning SHA-256 xeshini qaytaradi."""
    token = secrets.token_urlsafe(32)
    token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
    return token, token_hash


def hash_recipient_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def create_payment_payload() -> str:
    """Taxmin qilib bo'lmaydigan, buyurtmaga bog'lanadigan payload."""
    return "nexar_gift_" + secrets.token_urlsafe(24)


def build_recipient_link(bot_username: str, token: str) -> str:
    username = bot_username.strip().lstrip("@")
    if not username or not token:
        raise ValueError("Bot username yoki token mavjud emas.")
    return f"https://t.me/{username}?start=giftclaim_{token}"


async def claim_recipient(
    session,
    token: str,
    recipient_telegram_id: int,
    recipient_username: str | None,
) -> int | None:
    """
    Tokenni atomar ravishda bir marta ishlatadi.
    Muvaffaqiyatda order ID, aks holda None.
    """
    username = (recipient_username or "").strip().lstrip("@").lower()

    if not token or len(token) > 100 or not username:
        return None

    token_hash = hash_recipient_token(token)

    result = await session.execute(
        update(Order)
        .where(
            Order.recipient_token_hash == token_hash,
            Order.recipient_telegram_id.is_(None),
            Order.product == "gift",
            Order.status == "waiting_recipient",
            func.lower(Order.target) == username,
        )
        .values(
            recipient_telegram_id=recipient_telegram_id,
            recipient_token_hash=None,
            status="pending_payment",
            delivery_status="not_applicable",
        )
        .returning(Order.id)
    )

    order_id = result.scalar_one_or_none()
    if order_id is None:
        await session.rollback()
        return None

    await session.commit()
    return order_id


async def send_gift_invoice(bot, session, order_id: int) -> bool:
    """Oluvchi tasdiqlanganidan keyin xaridorga XTR invoice yuboradi."""
    result = await session.execute(
        select(Order, User)
        .join(User, User.id == Order.user_id)
        .where(Order.id == order_id)
    )
    row = result.first()

    if row is None:
        return False

    order, buyer = row

    if (
        order.product != "gift"
        or order.status != "pending_payment"
        or not order.recipient_telegram_id
        or not order.payment_payload
        or not order.amount_stars
        or not order.gift_telegram_id
    ):
        return False

    await bot.send_invoice(
        chat_id=buyer.telegram_id,
        title="NEXAR — Telegram Gift",
        description=(
            f"{order.note or 'Telegram Gift'}\n"
            "To‘lov tasdiqlangach sovg‘a oluvchiga yuboriladi."
        )[:255],
        payload=order.payment_payload,
        provider_token="",
        currency="XTR",
        prices=[
            LabeledPrice(
                label="Telegram Gift",
                amount=order.amount_stars,
            )
        ],
    )
    return True


async def confirm_gift_payment(
    session,
    *,
    buyer_telegram_id: int,
    payload: str,
    currency: str,
    total_amount: int,
    charge_id: str,
) -> int | None:
    """
    successful_payment ma'lumotlarini tekshiradi va to'lovni bir marta qayd etadi.
    Natija: order ID yoki None.
    """
    if (
        currency != "XTR"
        or not payload
        or not charge_id
        or total_amount <= 0
    ):
        return None

    result = await session.execute(
        select(Order, User)
        .join(User, User.id == Order.user_id)
        .where(
            Order.payment_payload == payload,
            User.telegram_id == buyer_telegram_id,
        )
        .with_for_update()
    )
    row = result.first()

    if row is None:
        return None

    order, buyer = row

    # Telegram bir xil to'lov yangilanishini qayta yuborsa,
    # avval qayd etilgan to'lovni taniymiz, lekin qayta hisoblamaymiz.
    if order.payment_charge_id:
        if (
            order.payment_charge_id == charge_id
            and order.product == "gift"
            and order.amount_stars == total_amount
            and order.status in {
                "paid",
                "processing",
                "completed",
                "delivery_unknown",
                "delivery_failed",
            }
        ):
            return order.id
        return None

    if (
        order.product != "gift"
        or order.status != "pending_payment"
        or order.amount_stars != total_amount
        or not order.recipient_telegram_id
        or not order.gift_telegram_id
    ):
        return None

    order.payment_charge_id = charge_id
    order.status = "paid"
    order.delivery_status = "paid"
    order.paid_at = datetime.now(timezone.utc)

    try:
        await session.commit()
    except IntegrityError:
        await session.rollback()
        return None

    return order.id


async def deliver_paid_gift(bot, session, order_id: int) -> bool:
    """
    Paid Gift'ni bir marta yuboradi.
    Noaniq Telegram xatosida delivery_unknown holatiga o'tadi.
    Bunday holat avtomatik qayta yuborilmaydi.
    """
    result = await session.execute(
        select(Order)
        .where(Order.id == order_id)
        .with_for_update()
    )
    order = result.scalar_one_or_none()

    if order is None:
        return False

    if (
        order.product != "gift"
        or order.status != "paid"
        or order.delivery_status != "paid"
        or not order.payment_charge_id
        or not order.recipient_telegram_id
        or not order.gift_telegram_id
    ):
        return False

    # Avval DB'da yuborish boshlanganini qayd qilamiz.
    order.delivery_status = "processing"
    order.status = "processing"
    await session.commit()

    try:
        success = await bot.send_gift(
            user_id=order.recipient_telegram_id,
            gift_id=order.gift_telegram_id,
        )
    except Exception as exc:
        # Timeout bo'lsa ham Telegram sovg'ani qabul qilgan bo'lishi mumkin.
        # Shu sababli qayta yuborish xavfli.
        async with session.begin():
            result = await session.execute(
                select(Order)
                .where(Order.id == order_id)
                .with_for_update()
            )
            current = result.scalar_one_or_none()
            if current:
                current.delivery_status = "unknown"
                current.status = "delivery_unknown"
                current.delivery_error = (
                    f"{type(exc).__name__}: {str(exc)[:1000]}"
                )
        return False

    async with session.begin():
        result = await session.execute(
            select(Order)
            .where(Order.id == order_id)
            .with_for_update()
        )
        current = result.scalar_one_or_none()

        if current is None:
            return False

        if success:
            current.delivery_status = "delivered"
            current.status = "completed"
            current.delivered_at = datetime.now(timezone.utc)
            current.delivery_error = None
        else:
            current.delivery_status = "failed"
            current.status = "delivery_failed"
            current.delivery_error = "Telegram sendGift muvaffaqiyatsiz javob qaytardi."

    return bool(success)
