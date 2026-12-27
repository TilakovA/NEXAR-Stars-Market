from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select, func, desc
from sqlalchemy.ext.asyncio import AsyncSession

from .config import get_settings
from .database import get_db
from .models import User, Order
from .security import validate_telegram_init_data, TelegramAuthError


router = APIRouter(prefix="/api/admin", tags=["admin"])
settings = get_settings()


async def require_admin(
    authorization: Optional[str] = Header(default=None),
) -> int:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Telegram avtorizatsiyasi talab qilinadi.")

    init_data = authorization.removeprefix("Bearer ").strip()
    try:
        telegram_user = validate_telegram_init_data(init_data)
    except TelegramAuthError as exc:
        raise HTTPException(status_code=401, detail="Telegram sessiyasi yaroqsiz yoki muddati tugagan.") from exc

    telegram_id = int(telegram_user["id"])
    if telegram_id not in settings.admins:
        raise HTTPException(status_code=403, detail="Admin panelga kirishga ruxsat yo‘q.")

    return telegram_id


class OrderStatusUpdate(BaseModel):
    status: str = Field(pattern="^(pending|pending_payment|completed|cancelled)$")


@router.get("/dashboard")
async def admin_dashboard(
    admin_id: int = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    users = (await db.execute(select(func.count(User.id)))).scalar_one()
    orders = (await db.execute(select(func.count(Order.id)))).scalar_one()
    completed = (await db.execute(
        select(func.count(Order.id)).where(Order.status == "completed")
    )).scalar_one()
    pending = (await db.execute(
        select(func.count(Order.id)).where(
            Order.status.in_(["pending", "pending_payment"])
        )
    )).scalar_one()
    cancelled = (await db.execute(
        select(func.count(Order.id)).where(Order.status == "cancelled")
    )).scalar_one()

    return {
        "admin_id": admin_id,
        "stats": {
            "users": users,
            "orders": orders,
            "completed": completed,
            "pending": pending,
            "cancelled": cancelled,
        },
        "system": {"api": "online", "database": "connected"},
    }


@router.get("/orders")
async def admin_orders(
    admin_id: int = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
    status: Optional[str] = Query(default=None),
    limit: int = Query(default=30, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
):
    query = select(Order).order_by(desc(Order.created_at)).limit(limit).offset(offset)
    if status:
        allowed = {"pending", "pending_payment", "completed", "cancelled"}
        if status not in allowed:
            raise HTTPException(status_code=400, detail="Buyurtma holati noto‘g‘ri.")
        query = select(Order).where(Order.status == status).order_by(desc(Order.created_at)).limit(limit).offset(offset)

    rows = (await db.execute(query)).scalars().all()
    return [
        {
            "id": row.id,
            "user_id": row.user_id,
            "product": row.product,
            "target": row.target,
            "quantity": row.quantity,
            "amount_uzs": row.amount_uzs,
            "status": row.status,
            "note": row.note,
            "created_at": row.created_at.isoformat() if row.created_at else None,
        }
        for row in rows
    ]


@router.patch("/orders/{order_id}/status")
async def update_order_status(
    order_id: int,
    payload: OrderStatusUpdate,
    admin_id: int = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    order = (await db.execute(select(Order).where(Order.id == order_id))).scalar_one_or_none()
    if order is None:
        raise HTTPException(status_code=404, detail="Buyurtma topilmadi.")

    order.status = payload.status
    await db.commit()
    await db.refresh(order)

    return {"success": True, "id": order.id, "status": order.status}


@router.get("/users")
async def admin_users(
    admin_id: int = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
    q: Optional[str] = Query(default=None, max_length=64),
    limit: int = Query(default=30, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
):
    query = select(User).order_by(desc(User.created_at)).limit(limit).offset(offset)
    if q:
        cleaned = q.strip().removeprefix("@")
        if cleaned.isdigit():
            query = select(User).where(User.telegram_id == int(cleaned)).limit(limit).offset(offset)
        else:
            query = select(User).where(User.username.ilike(f"%{cleaned}%")).order_by(desc(User.created_at)).limit(limit).offset(offset)

    rows = (await db.execute(query)).scalars().all()
    return [
        {
            "id": row.id,
            "telegram_id": row.telegram_id,
            "username": row.username,
            "first_name": row.first_name,
            "balance_uzs": row.balance_uzs,
            "created_at": row.created_at.isoformat() if row.created_at else None,
        }
        for row in rows
    ]
