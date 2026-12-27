from datetime import datetime, timezone, timedelta
from typing import Optional
import asyncio

from fastapi import (
    APIRouter,
    Depends,
    Header,
    HTTPException,
    Query,
)
from pydantic import BaseModel, Field
from sqlalchemy import select, func, desc
from sqlalchemy.ext.asyncio import AsyncSession

from .config import get_settings
from .database import get_db
from .models import (
    User,
    Order,
    Transaction,
    UserAdminState,
    PromoCode,
    AdminAuditLog,
    BroadcastLog,
    AdminSetting,
)
from .security import (
    validate_telegram_init_data,
    TelegramAuthError,
)


router = APIRouter(
    prefix="/api/admin",
    tags=["admin"],
)

settings = get_settings()


# ==========================================
# ADMIN AUTHENTICATION
# ==========================================

async def require_admin(
    authorization: Optional[str] = Header(default=None),
) -> int:

    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(
            status_code=401,
            detail="Telegram avtorizatsiyasi talab qilinadi.",
        )

    init_data = authorization.removeprefix("Bearer ").strip()

    try:
        telegram_user = validate_telegram_init_data(init_data)

    except TelegramAuthError as exc:
        raise HTTPException(
            status_code=401,
            detail="Telegram sessiyasi yaroqsiz yoki muddati tugagan.",
        ) from exc

    telegram_id = int(telegram_user["id"])

    if telegram_id not in settings.admins:
        raise HTTPException(
            status_code=403,
            detail="Admin panelga kirishga ruxsat yo‘q.",
        )

    return telegram_id


# ==========================================
# SCHEMAS
# ==========================================

class OrderStatusUpdate(BaseModel):
    status: str = Field(
        pattern="^(pending|pending_payment|completed|cancelled)$"
    )
    note: Optional[str] = Field(default=None, max_length=1000)


class BalanceUpdate(BaseModel):
    amount: int = Field(gt=0, le=1000000000)
    action: str = Field(pattern="^(add|subtract)$")
    reason: str = Field(default="Admin balans amaliyoti", max_length=500)


class BlockUpdate(BaseModel):
    blocked: bool
    reason: Optional[str] = Field(default=None, max_length=500)


class PromoCreate(BaseModel):
    code: str = Field(min_length=3, max_length=40)
    discount_percent: int = Field(ge=1, le=100)
    max_uses: int = Field(ge=1, le=1000000)
    expires_at: Optional[datetime] = None


class PromoStatusUpdate(BaseModel):
    active: bool


class BroadcastCreate(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    audience: str = Field(default="all", pattern="^(all|buyers)$")


class SettingUpdate(BaseModel):
    value: str = Field(max_length=2000)


# ==========================================
# AUDIT HELPER
# ==========================================

async def write_audit(
    db: AsyncSession,
    admin_id: int,
    action: str,
    entity: str = "system",
    details: Optional[str] = None,
):
    db.add(
        AdminAuditLog(
            admin_id=admin_id,
            action=action,
            entity=entity,
            details=details,
        )
    )


# ==========================================
# DASHBOARD
# ==========================================

@router.get("/dashboard")
async def admin_dashboard(
    admin_id: int = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):

    users = (
        await db.execute(
            select(func.count(User.id))
        )
    ).scalar_one()

    orders = (
        await db.execute(
            select(func.count(Order.id))
        )
    ).scalar_one()

    completed = (
        await db.execute(
            select(func.count(Order.id)).where(
                Order.status == "completed"
            )
        )
    ).scalar_one()

    pending = (
        await db.execute(
            select(func.count(Order.id)).where(
                Order.status.in_([
                    "pending",
                    "pending_payment",
                ])
            )
        )
    ).scalar_one()

    cancelled = (
        await db.execute(
            select(func.count(Order.id)).where(
                Order.status == "cancelled"
            )
        )
    ).scalar_one()

    revenue = (
        await db.execute(
            select(
                func.coalesce(func.sum(Order.amount_uzs), 0)
            ).where(
                Order.status == "completed"
            )
        )
    ).scalar_one()

    today = datetime.now(timezone.utc).date()

    today_revenue = (
        await db.execute(
            select(
                func.coalesce(func.sum(Order.amount_uzs), 0)
            ).where(
                Order.status == "completed",
                func.date(Order.created_at) == today,
            )
        )
    ).scalar_one()

    return {
        "admin_id": admin_id,
        "stats": {
            "users": users,
            "orders": orders,
            "completed": completed,
            "pending": pending,
            "cancelled": cancelled,
            "revenue": int(revenue or 0),
            "today_revenue": int(today_revenue or 0),
        },
        "system": {
            "api": "online",
            "database": "connected",
        },
    }


# ==========================================
# ORDERS
# ==========================================

@router.get("/orders")
async def admin_orders(
    admin_id: int = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
    status: Optional[str] = Query(default=None),
    q: Optional[str] = Query(default=None, max_length=100),
    limit: int = Query(default=30, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
):

    query = select(Order).order_by(
        desc(Order.created_at)
    )

    if status:
        allowed = {
            "pending",
            "pending_payment",
            "completed",
            "cancelled",
        }

        if status not in allowed:
            raise HTTPException(
                status_code=400,
                detail="Buyurtma holati noto‘g‘ri.",
            )

        query = query.where(Order.status == status)

    if q:
        cleaned = q.strip()

        if cleaned.isdigit():
            query = query.where(
                Order.id == int(cleaned)
            )
        else:
            query = query.where(
                Order.target.ilike(f"%{cleaned}%")
            )

    query = query.limit(limit).offset(offset)

    rows = (
        await db.execute(query)
    ).scalars().all()

    result = []

    for row in rows:
        user = (
            await db.execute(
                select(User).where(
                    User.id == row.user_id
                )
            )
        ).scalar_one_or_none()

        result.append({
            "id": row.id,
            "user_id": row.user_id,
            "telegram_id": user.telegram_id if user else None,
            "username": user.username if user else None,
            "first_name": user.first_name if user else None,
            "product": row.product,
            "target": row.target,
            "quantity": row.quantity,
            "amount_uzs": row.amount_uzs,
            "status": row.status,
            "note": row.note,
            "created_at": (
                row.created_at.isoformat()
                if row.created_at else None
            ),
        })

    return result


@router.patch("/orders/{order_id}/status")
async def update_order_status(
    order_id: int,
    payload: OrderStatusUpdate,
    admin_id: int = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):

    order = (
        await db.execute(
            select(Order).where(
                Order.id == order_id
            )
        )
    ).scalar_one_or_none()

    if order is None:
        raise HTTPException(
            status_code=404,
            detail="Buyurtma topilmadi.",
        )

    old_status = order.status
    order.status = payload.status

    if payload.note is not None:
        order.note = payload.note

    await write_audit(
        db,
        admin_id,
        "order_status_changed",
        "order",
        f"Order #{order.id}: {old_status} -> {payload.status}",
    )

    await db.commit()
    await db.refresh(order)

    return {
        "success": True,
        "id": order.id,
        "status": order.status,
    }


# ==========================================
# USERS LIST
# ==========================================

@router.get("/users")
async def admin_users(
    admin_id: int = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
    q: Optional[str] = Query(default=None, max_length=64),
    limit: int = Query(default=30, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
):

    query = select(User).order_by(
        desc(User.created_at)
    )

    if q:
        cleaned = q.strip().removeprefix("@")

        if cleaned.isdigit():
            query = query.where(
                User.telegram_id == int(cleaned)
            )
        else:
            query = query.where(
                User.username.ilike(f"%{cleaned}%")
            )

    rows = (
        await db.execute(
            query.limit(limit).offset(offset)
        )
    ).scalars().all()

    result = []

    for user in rows:
        state = (
            await db.execute(
                select(UserAdminState).where(
                    UserAdminState.telegram_id == user.telegram_id
                )
            )
        ).scalar_one_or_none()

        result.append({
            "id": user.id,
            "telegram_id": user.telegram_id,
            "username": user.username,
            "first_name": user.first_name,
            "balance_uzs": user.balance_uzs,
            "is_blocked": bool(state and state.is_blocked),
            "created_at": (
                user.created_at.isoformat()
                if user.created_at else None
            ),
        })

    return result


# ==========================================
# USER DETAILS + ORDER HISTORY
# ==========================================

@router.get("/users/{user_id}")
async def admin_user_detail(
    user_id: int,
    admin_id: int = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):

    user = (
        await db.execute(
            select(User).where(User.id == user_id)
        )
    ).scalar_one_or_none()

    if user is None:
        raise HTTPException(
            status_code=404,
            detail="Foydalanuvchi topilmadi.",
        )

    state = (
        await db.execute(
            select(UserAdminState).where(
                UserAdminState.telegram_id == user.telegram_id
            )
        )
    ).scalar_one_or_none()

    orders = (
        await db.execute(
            select(Order)
            .where(Order.user_id == user.id)
            .order_by(desc(Order.created_at))
            .limit(50)
        )
    ).scalars().all()

    return {
        "user": {
            "id": user.id,
            "telegram_id": user.telegram_id,
            "username": user.username,
            "first_name": user.first_name,
            "balance_uzs": user.balance_uzs,
            "is_blocked": bool(state and state.is_blocked),
            "created_at": (
                user.created_at.isoformat()
                if user.created_at else None
            ),
        },
        "orders": [
            {
                "id": order.id,
                "product": order.product,
                "target": order.target,
                "quantity": order.quantity,
                "amount_uzs": order.amount_uzs,
                "status": order.status,
                "created_at": (
                    order.created_at.isoformat()
                    if order.created_at else None
                ),
            }
            for order in orders
        ],
    }


# ==========================================
# USER BALANCE MANAGEMENT
# ==========================================

@router.patch("/users/{user_id}/balance")
async def update_user_balance(
    user_id: int,
    payload: BalanceUpdate,
    admin_id: int = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):

    user = (
        await db.execute(
            select(User).where(User.id == user_id)
        )
    ).scalar_one_or_none()

    if user is None:
        raise HTTPException(
            status_code=404,
            detail="Foydalanuvchi topilmadi.",
        )

    if payload.action == "add":
        user.balance_uzs += payload.amount
        transaction_kind = "admin_credit"

    else:
        if user.balance_uzs < payload.amount:
            raise HTTPException(
                status_code=400,
                detail="Foydalanuvchi balansida mablag‘ yetarli emas.",
            )

        user.balance_uzs -= payload.amount
        transaction_kind = "admin_debit"

    db.add(
        Transaction(
            user_id=user.id,
            kind=transaction_kind,
            amount_uzs=payload.amount,
            status="completed",
            external_id=f"admin:{admin_id}",
        )
    )

    await write_audit(
        db,
        admin_id,
        "balance_updated",
        "user",
        (
            f"Telegram ID: {user.telegram_id}; "
            f"action: {payload.action}; "
            f"amount: {payload.amount}; "
            f"reason: {payload.reason}"
        ),
    )

    await db.commit()
    await db.refresh(user)

    return {
        "success": True,
        "balance_uzs": user.balance_uzs,
    }


# ==========================================
# USER BLOCK / UNBLOCK
# ==========================================

@router.patch("/users/{user_id}/block")
async def update_user_block(
    user_id: int,
    payload: BlockUpdate,
    admin_id: int = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):

    user = (
        await db.execute(
            select(User).where(User.id == user_id)
        )
    ).scalar_one_or_none()

    if user is None:
        raise HTTPException(
            status_code=404,
            detail="Foydalanuvchi topilmadi.",
        )

    state = (
        await db.execute(
            select(UserAdminState).where(
                UserAdminState.telegram_id == user.telegram_id
            )
        )
    ).scalar_one_or_none()

    if state is None:
        state = UserAdminState(
            telegram_id=user.telegram_id,
            is_blocked=payload.blocked,
            reason=payload.reason,
        )
        db.add(state)

    else:
        state.is_blocked = payload.blocked
        state.reason = payload.reason

    await write_audit(
        db,
        admin_id,
        "user_blocked" if payload.blocked else "user_unblocked",
        "user",
        f"Telegram ID: {user.telegram_id}; reason: {payload.reason or '-'}",
    )

    await db.commit()

    return {
        "success": True,
        "is_blocked": payload.blocked,
    }


# ==========================================
# STATISTICS
# ==========================================

@router.get("/statistics")
async def admin_statistics(
    admin_id: int = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):

    now = datetime.now(timezone.utc)
    today = now.date()

    month_start = today.replace(day=1)

    daily = (
        await db.execute(
            select(
                func.count(Order.id),
                func.coalesce(func.sum(Order.amount_uzs), 0),
            ).where(
                Order.status == "completed",
                func.date(Order.created_at) == today,
            )
        )
    ).one()

    monthly = (
        await db.execute(
            select(
                func.count(Order.id),
                func.coalesce(func.sum(Order.amount_uzs), 0),
            ).where(
                Order.status == "completed",
                Order.created_at >= datetime(
                    month_start.year,
                    month_start.month,
                    1,
                    tzinfo=timezone.utc,
                ),
            )
        )
    ).one()

    products = (
        await db.execute(
            select(
                Order.product,
                func.count(Order.id),
                func.coalesce(func.sum(Order.amount_uzs), 0),
            )
            .where(Order.status == "completed")
            .group_by(Order.product)
        )
    ).all()

    last_days = []

    for offset in range(6, -1, -1):
        day = today - timedelta(days=offset)

        row = (
            await db.execute(
                select(
                    func.count(Order.id),
                    func.coalesce(func.sum(Order.amount_uzs), 0),
                ).where(
                    Order.status == "completed",
                    func.date(Order.created_at) == day,
                )
            )
        ).one()

        last_days.append({
            "date": day.isoformat(),
            "orders": row[0],
            "revenue": int(row[1] or 0),
        })

    return {
        "daily": {
            "orders": daily[0],
            "revenue": int(daily[1] or 0),
        },
        "monthly": {
            "orders": monthly[0],
            "revenue": int(monthly[1] or 0),
        },
        "products": [
            {
                "product": row[0],
                "orders": row[1],
                "revenue": int(row[2] or 0),
            }
            for row in products
        ],
        "last_7_days": last_days,
    }


# ==========================================
# PROMO CODES
# ==========================================

@router.get("/promos")
async def list_promos(
    admin_id: int = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):

    rows = (
        await db.execute(
            select(PromoCode).order_by(
                desc(PromoCode.created_at)
            )
        )
    ).scalars().all()

    return [
        {
            "id": row.id,
            "code": row.code,
            "discount_percent": row.discount_percent,
            "max_uses": row.max_uses,
            "used_count": row.used_count,
            "is_active": row.is_active,
            "expires_at": (
                row.expires_at.isoformat()
                if row.expires_at else None
            ),
            "created_at": (
                row.created_at.isoformat()
                if row.created_at else None
            ),
        }
        for row in rows
    ]


@router.post("/promos", status_code=201)
async def create_promo(
    payload: PromoCreate,
    admin_id: int = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):

    code = payload.code.strip().upper()

    existing = (
        await db.execute(
            select(PromoCode).where(
                PromoCode.code == code
            )
        )
    ).scalar_one_or_none()

    if existing:
        raise HTTPException(
            status_code=409,
            detail="Bu promo-kod avval yaratilgan.",
        )

    promo = PromoCode(
        code=code,
        discount_percent=payload.discount_percent,
        max_uses=payload.max_uses,
        expires_at=payload.expires_at,
        is_active=True,
    )

    db.add(promo)

    await write_audit(
        db,
        admin_id,
        "promo_created",
        "promo",
        f"Code: {code}; discount: {payload.discount_percent}%",
    )

    await db.commit()
    await db.refresh(promo)

    return {
        "success": True,
        "id": promo.id,
        "code": promo.code,
    }


@router.patch("/promos/{promo_id}")
async def update_promo(
    promo_id: int,
    payload: PromoStatusUpdate,
    admin_id: int = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):

    promo = (
        await db.execute(
            select(PromoCode).where(
                PromoCode.id == promo_id
            )
        )
    ).scalar_one_or_none()

    if promo is None:
        raise HTTPException(
            status_code=404,
            detail="Promo-kod topilmadi.",
        )

    promo.is_active = payload.active

    await write_audit(
        db,
        admin_id,
        "promo_status_changed",
        "promo",
        f"{promo.code}: active={payload.active}",
    )

    await db.commit()

    return {
        "success": True,
        "active": promo.is_active,
    }


# ==========================================
# BROADCAST NOTIFICATIONS
# ==========================================

@router.post("/broadcast")
async def send_broadcast(
    payload: BroadcastCreate,
    admin_id: int = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):

    from .bot import bot

    if payload.audience == "buyers":
        user_ids_query = (
            select(User.telegram_id)
            .join(Order, Order.user_id == User.id)
            .distinct()
        )
    else:
        user_ids_query = select(User.telegram_id)

    user_ids = (
        await db.execute(user_ids_query)
    ).scalars().all()

    blocked_ids = (
        await db.execute(
            select(UserAdminState.telegram_id).where(
                UserAdminState.is_blocked.is_(True)
            )
        )
    ).scalars().all()

    blocked_set = set(blocked_ids)

    recipients = [
        telegram_id
        for telegram_id in user_ids
        if telegram_id not in blocked_set
    ]

    sent = 0
    failed = 0

    for telegram_id in recipients:
        try:
            await bot.send_message(
                chat_id=telegram_id,
                text=payload.message,
            )
            sent += 1

        except Exception:
            failed += 1

        await asyncio.sleep(0.04)

    db.add(
        BroadcastLog(
            admin_id=admin_id,
            message=payload.message,
            audience=payload.audience,
            total=len(recipients),
            sent=sent,
            failed=failed,
        )
    )

    await write_audit(
        db,
        admin_id,
        "broadcast_sent",
        "notification",
        f"Audience: {payload.audience}; sent: {sent}; failed: {failed}",
    )

    await db.commit()

    return {
        "success": True,
        "total": len(recipients),
        "sent": sent,
        "failed": failed,
    }


@router.get("/broadcasts")
async def broadcast_history(
    admin_id: int = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):

    rows = (
        await db.execute(
            select(BroadcastLog)
            .order_by(desc(BroadcastLog.created_at))
            .limit(50)
        )
    ).scalars().all()

    return [
        {
            "id": row.id,
            "message": row.message,
            "audience": row.audience,
            "total": row.total,
            "sent": row.sent,
            "failed": row.failed,
            "created_at": (
                row.created_at.isoformat()
                if row.created_at else None
            ),
        }
        for row in rows
    ]


# ==========================================
# SECURITY / AUDIT LOGS
# ==========================================

@router.get("/audit")
async def audit_logs(
    admin_id: int = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
    limit: int = Query(default=50, ge=1, le=100),
):

    rows = (
        await db.execute(
            select(AdminAuditLog)
            .order_by(desc(AdminAuditLog.created_at))
            .limit(limit)
        )
    ).scalars().all()

    return [
        {
            "id": row.id,
            "admin_id": row.admin_id,
            "action": row.action,
            "entity": row.entity,
            "details": row.details,
            "created_at": (
                row.created_at.isoformat()
                if row.created_at else None
            ),
        }
        for row in rows
    ]


@router.get("/security")
async def security_info(
    admin_id: int = Depends(require_admin),
):

    return {
        "current_admin": admin_id,
        "authorized_admins": sorted(settings.admins),
        "authentication": "Telegram WebApp initData",
        "admin_access": "restricted",
    }


# ==========================================
# ADMIN SETTINGS
# ==========================================

@router.get("/settings")
async def get_admin_settings(
    admin_id: int = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):

    rows = (
        await db.execute(
            select(AdminSetting).order_by(AdminSetting.key)
        )
    ).scalars().all()

    return {
        "admin_id": admin_id,
        "settings": [
            {
                "key": row.key,
                "value": row.value,
                "updated_at": (
                    row.updated_at.isoformat()
                    if row.updated_at else None
                ),
            }
            for row in rows
        ],
    }


@router.put("/settings/{key}")
async def update_admin_setting(
    key: str,
    payload: SettingUpdate,
    admin_id: int = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):

    allowed_keys = {
        "panel_title",
        "support_username",
        "maintenance_notice",
    }

    if key not in allowed_keys:
        raise HTTPException(
            status_code=400,
            detail="Bu sozlamani o‘zgartirish mumkin emas.",
        )

    row = (
        await db.execute(
            select(AdminSetting).where(
                AdminSetting.key == key
            )
        )
    ).scalar_one_or_none()

    if row is None:
        row = AdminSetting(
            key=key,
            value=payload.value,
        )
        db.add(row)
    else:
        row.value = payload.value

    await write_audit(
        db,
        admin_id,
        "setting_updated",
        "settings",
        f"{key} updated",
    )

    await db.commit()

    return {
        "success": True,
        "key": key,
        "value": payload.value,
    }
