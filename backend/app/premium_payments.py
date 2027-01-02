"""Balansdan to'lanadigan buyurtmalar: Premium, Stars, Boost.

- Narx buyurtma ochilayotganda balansdan bitta UPDATE bilan yechiladi.
- Bitta so'rov (request_id) bir marta yechiladi.
- Bekor qilinganda pul bir marta qaytadi.
- order_payments'da yozuvi yo'q (to'lanmagan) buyurtmaga pul qaytarilmaydi.
"""

from fastapi import HTTPException
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from . import wallet
from .models import Order, OrderPayment, Transaction, User


async def _order_by_request(db: AsyncSession, request_key: str | None) -> Order | None:
    if not request_key:
        return None

    return (await db.execute(
        select(Order)
        .join(OrderPayment, OrderPayment.order_id == Order.id)
        .where(OrderPayment.request_key == request_key)
    )).scalar_one_or_none()


async def purchase(
    db: AsyncSession,
    user: User,
    *,
    price: int,
    target: str,
    note: str,
    request_id: str | None,
    product: str = "premium",
    quantity: int = 1,
    attach=None,
) -> tuple[Order, bool]:
    """(buyurtma, yangi ochildimi). Pul va buyurtma bitta tranzaksiyada."""
    # rollback'dan keyin ORM obyektini o'qib bo'lmaydi, ID'ni hozir olamiz.
    user_id = user.id
    request_key = f"{user_id}:{request_id}" if request_id else None

    previous = await _order_by_request(db, request_key)

    if previous is not None:
        return previous, False

    try:
        if await wallet.debit(db, user_id, price) is None:
            await db.rollback()

            # Parallel kelgan nusxa so'rov pulni yechib bo'lgan bo'lishi mumkin.
            previous = await _order_by_request(db, request_key)

            if previous is not None:
                return previous, False

            raise HTTPException(400, "Balansingizda mablag‘ yetarli emas.")

        order = Order(
            user_id=user_id,
            product=product,
            target=target,
            quantity=quantity,
            amount_uzs=price,
            status="pending",
            note=note,
        )
        db.add(order)
        await db.flush()

        db.add(OrderPayment(order_id=order.id, request_key=request_key, state="paid"))
        db.add(Transaction(
            user_id=user_id,
            kind=f"{product}_purchase",
            amount_uzs=price,
            status="completed",
            external_id=f"{product}:{order.id}",
        ))
        # Buyurtma bilan birga saqlanadigan yozuv (masalan, avto yuborish).
        if attach is not None:
            db.add(attach(order.id))
        await db.commit()
    except IntegrityError:
        await db.rollback()
        previous = await _order_by_request(db, request_key)

        if previous is not None:
            return previous, False

        raise

    return order, True


async def refund(db: AsyncSession, order: Order) -> int:
    """To'langan buyurtma pulini bir marta qaytaradi (commit chaqiruvchida).

    Qaytarilgan summani beradi; to'lanmagan yoki qaytarilgan bo'lsa 0.
    """
    result = await db.execute(
        update(OrderPayment)
        .where(
            OrderPayment.order_id == order.id,
            OrderPayment.state == "paid",
        )
        .values(state="refunded")
        .returning(OrderPayment.order_id)
        .execution_options(synchronize_session=False)
    )

    if result.scalar_one_or_none() is None:
        return 0

    await wallet.credit(db, order.user_id, order.amount_uzs)
    db.add(Transaction(
        user_id=order.user_id,
        kind=f"{order.product}_refund",
        amount_uzs=order.amount_uzs,
        status="completed",
        external_id=f"refund:{order.id}",
    ))
    return order.amount_uzs


async def is_refunded(db: AsyncSession, order_id: int) -> bool:
    state = (await db.execute(
        select(OrderPayment.state).where(OrderPayment.order_id == order_id)
    )).scalar_one_or_none()
    return state == "refunded"
