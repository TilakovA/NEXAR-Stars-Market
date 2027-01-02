
from datetime import datetime, timezone, timedelta
from zoneinfo import ZoneInfo
from typing import Optional
import asyncio
import json
import secrets
import re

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

from . import premium_delivery, premium_payments, wallet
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
from .rate_limit import RateLimiter


router = APIRouter(prefix="/api/admin", tags=["admin"])
settings = get_settings()

TASHKENT_TZ = ZoneInfo("Asia/Tashkent")


def tashkent_day_bounds(day):
    """Toshkentdagi bir kunning UTC boshlanishi va tugashini qaytaradi."""
    local_start = datetime.combine(
        day, datetime.min.time(), tzinfo=TASHKENT_TZ
    )
    local_end = local_start + timedelta(days=1)

    return (
        local_start.astimezone(timezone.utc),
        local_end.astimezone(timezone.utc),
    )

# Har bir admin uchun so'rov va ommaviy xabar limitlari.
admin_rate_limit = RateLimiter(120, 60)
broadcast_rate_limit = RateLimiter(1, 300)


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

    admin_rate_limit.check(telegram_id)
    return telegram_id


class OrderStatusUpdate(BaseModel):
    status: str = Field(pattern="^(pending|pending_payment|completed|cancelled)$")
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


class BotStarsTopupCreate(BaseModel):
    amount: int = Field(ge=1, le=100000)


class SettingsBatchUpdate(BaseModel):
    settings: dict[str, str]


async def write_audit(
    db: AsyncSession,
    admin_id: int,
    action: str,
    entity: str = "system",
    details: Optional[str] = None,
):
    db.add(AdminAuditLog(
        admin_id=admin_id,
        action=action,
        entity=entity,
        details=details,
    ))


@router.get("/dashboard")
async def admin_dashboard(
    admin_id: int = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    users = (await db.execute(select(func.count(User.id)))).scalar_one()
    orders = (await db.execute(select(func.count(Order.id)))).scalar_one()
    completed = (await db.execute(select(func.count(Order.id)).where(Order.status == "completed"))).scalar_one()
    pending = (await db.execute(select(func.count(Order.id)).where(Order.status.in_(["pending", "pending_payment"])))).scalar_one()
    cancelled = (await db.execute(select(func.count(Order.id)).where(Order.status == "cancelled"))).scalar_one()
    revenue = (await db.execute(select(func.coalesce(func.sum(Order.amount_uzs), 0)).where(Order.status == "completed"))).scalar_one()

    today = datetime.now(TASHKENT_TZ).date()
    today_start, today_end = tashkent_day_bounds(today)

    today_revenue = (await db.execute(
        select(func.coalesce(func.sum(Order.amount_uzs), 0)).where(
            Order.status == "completed",
            Order.created_at >= today_start,
            Order.created_at < today_end,
        )
    )).scalar_one()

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
        "system": {"api": "online", "database": "connected"},
    }


@router.get("/orders")
async def admin_orders(
    admin_id: int = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
    status: Optional[str] = Query(default=None),
    q: Optional[str] = Query(default=None, max_length=100),
    limit: int = Query(default=30, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
):
    query = select(Order).order_by(desc(Order.created_at))

    if status:
        allowed = {"pending", "pending_payment", "completed", "cancelled"}
        if status not in allowed:
            raise HTTPException(status_code=400, detail="Buyurtma holati noto‘g‘ri.")
        query = query.where(Order.status == status)

    if q:
        cleaned = q.strip()
        if cleaned.isdigit():
            query = query.where(Order.id == int(cleaned))
        else:
            query = query.where(Order.target.ilike(f"%{cleaned}%"))

    rows = (await db.execute(query.limit(limit).offset(offset))).scalars().all()
    result = []

    for row in rows:
        user = (await db.execute(select(User).where(User.id == row.user_id))).scalar_one_or_none()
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
            "created_at": row.created_at.isoformat() if row.created_at else None,
        })

    return result


@router.patch("/orders/{order_id}/status")
async def update_order_status(
    order_id: int,
    payload: OrderStatusUpdate,
    admin_id: int = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    # FOR UPDATE: bir vaqtdagi ikki o'zgarish navbat bilan bajarilsin.
    order = (await db.execute(
        select(Order).where(Order.id == order_id).with_for_update()
    )).scalar_one_or_none()
    if order is None:
        raise HTTPException(status_code=404, detail="Buyurtma topilmadi.")

    old_status = order.status

    if await premium_delivery.is_open(db, order.id):
        raise HTTPException(
            status_code=409,
            detail="Premium avto yuborilmoqda. Bir necha daqiqadan keyin urinib ko‘ring.",
        )

    if payload.status != "completed" and await premium_delivery.is_delivered(db, order.id):
        raise HTTPException(
            status_code=409,
            detail="Premium yuborib bo‘lingan, holatini o‘zgartirib bo‘lmaydi.",
        )

    if payload.status != "cancelled" and await premium_payments.is_refunded(db, order.id):
        raise HTTPException(
            status_code=409,
            detail="Bu buyurtmaning puli qaytarilgan, holatini o‘zgartirib bo‘lmaydi.",
        )

    refunded = 0

    if payload.status == "cancelled":
        refunded = await premium_payments.refund(db, order)

    order.status = payload.status
    if payload.note is not None:
        order.note = payload.note

    owner_result = await db.execute(
        select(User).where(User.id == order.user_id)
    )
    owner = owner_result.scalar_one_or_none()

    await write_audit(db, admin_id, "order_status_changed", "order", f"Order #{order.id}: {old_status} -> {payload.status}"
        + (f" (qaytarildi: {refunded} so‘m)" if refunded else ""))
    await db.commit()
    await db.refresh(order)

    if old_status != order.status and owner is not None:
        from .bot import notify_order_status_changed
        await notify_order_status_changed(
            owner.telegram_id,
            order.id,
            order.product,
            order.status,
            refunded_uzs=refunded,
        )

    return {"success": True, "id": order.id, "status": order.status}


@router.get("/users")
async def admin_users(
    admin_id: int = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
    q: Optional[str] = Query(default=None, max_length=64),
    limit: int = Query(default=30, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
):
    query = select(User).order_by(desc(User.created_at))

    if q:
        cleaned = q.strip().removeprefix("@")
        if cleaned.isdigit():
            query = query.where(User.telegram_id == int(cleaned))
        else:
            query = query.where(User.username.ilike(f"%{cleaned}%"))

    rows = (await db.execute(query.limit(limit).offset(offset))).scalars().all()
    result = []

    for user in rows:
        state = (await db.execute(
            select(UserAdminState).where(UserAdminState.telegram_id == user.telegram_id)
        )).scalar_one_or_none()

        result.append({
            "id": user.id,
            "telegram_id": user.telegram_id,
            "username": user.username,
            "first_name": user.first_name,
            "balance_uzs": user.balance_uzs,
            "is_blocked": bool(state and state.is_blocked),
            "created_at": user.created_at.isoformat() if user.created_at else None,
        })

    return result


@router.get("/users/{user_id}")
async def admin_user_detail(
    user_id: int,
    admin_id: int = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    user = (await db.execute(select(User).where(User.id == user_id))).scalar_one_or_none()
    if user is None:
        raise HTTPException(status_code=404, detail="Foydalanuvchi topilmadi.")

    state = (await db.execute(
        select(UserAdminState).where(UserAdminState.telegram_id == user.telegram_id)
    )).scalar_one_or_none()

    orders = (await db.execute(
        select(Order).where(Order.user_id == user.id).order_by(desc(Order.created_at)).limit(50)
    )).scalars().all()

    return {
        "user": {
            "id": user.id,
            "telegram_id": user.telegram_id,
            "username": user.username,
            "first_name": user.first_name,
            "balance_uzs": user.balance_uzs,
            "is_blocked": bool(state and state.is_blocked),
            "created_at": user.created_at.isoformat() if user.created_at else None,
        },
        "orders": [{
            "id": order.id,
            "product": order.product,
            "target": order.target,
            "quantity": order.quantity,
            "amount_uzs": order.amount_uzs,
            "status": order.status,
            "created_at": order.created_at.isoformat() if order.created_at else None,
        } for order in orders],
    }


@router.patch("/users/{user_id}/balance")
async def update_user_balance(
    user_id: int,
    payload: BalanceUpdate,
    admin_id: int = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    user = (await db.execute(select(User).where(User.id == user_id))).scalar_one_or_none()
    if user is None:
        raise HTTPException(status_code=404, detail="Foydalanuvchi topilmadi.")

    # Bazada bitta UPDATE: xarid bilan bir vaqtga tushsa ham hisob adashmaydi.
    if payload.action == "add":
        new_balance = await wallet.credit(db, user.id, payload.amount)
        transaction_kind = "admin_credit"
    else:
        new_balance = await wallet.debit(db, user.id, payload.amount)
        if new_balance is None:
            raise HTTPException(status_code=400, detail="Foydalanuvchi balansida mablag‘ yetarli emas.")
        transaction_kind = "admin_debit"

    db.add(Transaction(
        user_id=user.id,
        kind=transaction_kind,
        amount_uzs=payload.amount,
        status="completed",
        # external_id unikal: har bir amal uchun alohida qiymat.
        external_id=f"admin:{admin_id}:{secrets.token_hex(8)}",
    ))

    await write_audit(db, admin_id, "balance_updated", "user",
        f"Telegram ID: {user.telegram_id}; action: {payload.action}; amount: {payload.amount}; reason: {payload.reason}")
    await db.commit()

    return {"success": True, "balance_uzs": new_balance}


@router.patch("/users/{user_id}/block")
async def update_user_block(
    user_id: int,
    payload: BlockUpdate,
    admin_id: int = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    user = (await db.execute(select(User).where(User.id == user_id))).scalar_one_or_none()
    if user is None:
        raise HTTPException(status_code=404, detail="Foydalanuvchi topilmadi.")

    state = (await db.execute(
        select(UserAdminState).where(UserAdminState.telegram_id == user.telegram_id)
    )).scalar_one_or_none()

    if state is None:
        db.add(UserAdminState(telegram_id=user.telegram_id, is_blocked=payload.blocked, reason=payload.reason))
    else:
        state.is_blocked = payload.blocked
        state.reason = payload.reason

    await write_audit(db, admin_id, "user_blocked" if payload.blocked else "user_unblocked",
        "user", f"Telegram ID: {user.telegram_id}; reason: {payload.reason or '-'}")
    await db.commit()

    return {"success": True, "is_blocked": payload.blocked}


@router.get("/statistics")
async def admin_statistics(
    admin_id: int = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    today = datetime.now(TASHKENT_TZ).date()
    today_start, today_end = tashkent_day_bounds(today)

    daily = (await db.execute(
        select(
            func.count(Order.id),
            func.coalesce(func.sum(Order.amount_uzs), 0),
        ).where(
            Order.status == "completed",
            Order.created_at >= today_start,
            Order.created_at < today_end,
        )
    )).one()

    month_start_local = datetime.combine(
        today.replace(day=1),
        datetime.min.time(),
        tzinfo=TASHKENT_TZ,
    )

    if today.month == 12:
        next_month_local = month_start_local.replace(
            year=today.year + 1, month=1
        )
    else:
        next_month_local = month_start_local.replace(
            month=today.month + 1
        )

    month_start_utc = month_start_local.astimezone(timezone.utc)
    next_month_utc = next_month_local.astimezone(timezone.utc)

    monthly = (await db.execute(
        select(
            func.count(Order.id),
            func.coalesce(func.sum(Order.amount_uzs), 0),
        ).where(
            Order.status == "completed",
            Order.created_at >= month_start_utc,
            Order.created_at < next_month_utc,
        )
    )).one()

    products = (await db.execute(
        select(
            Order.product,
            func.count(Order.id),
            func.coalesce(func.sum(Order.amount_uzs), 0),
        )
        .where(Order.status == "completed")
        .group_by(Order.product)
    )).all()

    last_days = []
    for offset in range(6, -1, -1):
        day = today - timedelta(days=offset)
        day_start, day_end = tashkent_day_bounds(day)

        row = (await db.execute(
            select(
                func.count(Order.id),
                func.coalesce(func.sum(Order.amount_uzs), 0),
            ).where(
                Order.status == "completed",
                Order.created_at >= day_start,
                Order.created_at < day_end,
            )
        )).one()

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


@router.get("/promos")
async def list_promos(
    admin_id: int = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    rows = (await db.execute(select(PromoCode).order_by(desc(PromoCode.created_at)))).scalars().all()
    return [{
        "id": row.id,
        "code": row.code,
        "discount_percent": row.discount_percent,
        "max_uses": row.max_uses,
        "used_count": row.used_count,
        "is_active": row.is_active,
        "expires_at": row.expires_at.isoformat() if row.expires_at else None,
        "created_at": row.created_at.isoformat() if row.created_at else None,
    } for row in rows]


@router.post("/promos", status_code=201)
async def create_promo(
    payload: PromoCreate,
    admin_id: int = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    code = payload.code.strip().upper()
    existing = (await db.execute(select(PromoCode).where(PromoCode.code == code))).scalar_one_or_none()
    if existing:
        raise HTTPException(status_code=409, detail="Bu promo-kod avval yaratilgan.")

    promo = PromoCode(
        code=code,
        discount_percent=payload.discount_percent,
        max_uses=payload.max_uses,
        expires_at=payload.expires_at,
        is_active=True,
    )
    db.add(promo)
    await write_audit(db, admin_id, "promo_created", "promo", f"Code: {code}; discount: {payload.discount_percent}%")
    await db.commit()
    await db.refresh(promo)

    return {"success": True, "id": promo.id, "code": promo.code}


@router.patch("/promos/{promo_id}")
async def update_promo(
    promo_id: int,
    payload: PromoStatusUpdate,
    admin_id: int = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    promo = (await db.execute(select(PromoCode).where(PromoCode.id == promo_id))).scalar_one_or_none()
    if promo is None:
        raise HTTPException(status_code=404, detail="Promo-kod topilmadi.")

    promo.is_active = payload.active
    await write_audit(db, admin_id, "promo_status_changed", "promo", f"{promo.code}: active={payload.active}")
    await db.commit()

    return {"success": True, "active": promo.is_active}


@router.post("/broadcast")
async def send_broadcast(
    payload: BroadcastCreate,
    admin_id: int = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    broadcast_rate_limit.check(admin_id)

    from .bot import bot

    if payload.audience == "buyers":
        user_ids_query = select(User.telegram_id).join(Order, Order.user_id == User.id).distinct()
    else:
        user_ids_query = select(User.telegram_id)

    user_ids = (await db.execute(user_ids_query)).scalars().all()
    blocked_ids = (await db.execute(
        select(UserAdminState.telegram_id).where(UserAdminState.is_blocked.is_(True))
    )).scalars().all()

    blocked_set = set(blocked_ids)
    recipients = [telegram_id for telegram_id in user_ids if telegram_id not in blocked_set]
    sent = failed = 0

    for telegram_id in recipients:
        try:
            await bot.send_message(chat_id=telegram_id, text=payload.message)
            sent += 1
        except Exception:
            failed += 1
        await asyncio.sleep(0.04)

    db.add(BroadcastLog(
        admin_id=admin_id,
        message=payload.message,
        audience=payload.audience,
        total=len(recipients),
        sent=sent,
        failed=failed,
    ))
    await write_audit(db, admin_id, "broadcast_sent", "notification",
        f"Audience: {payload.audience}; sent: {sent}; failed: {failed}")
    await db.commit()

    return {"success": True, "total": len(recipients), "sent": sent, "failed": failed}


@router.get("/broadcasts")
async def broadcast_history(
    admin_id: int = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    rows = (await db.execute(
        select(BroadcastLog).order_by(desc(BroadcastLog.created_at)).limit(50)
    )).scalars().all()

    return [{
        "id": row.id,
        "message": row.message,
        "audience": row.audience,
        "total": row.total,
        "sent": row.sent,
        "failed": row.failed,
        "created_at": row.created_at.isoformat() if row.created_at else None,
    } for row in rows]


@router.get("/audit")
async def audit_logs(
    admin_id: int = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
    limit: int = Query(default=50, ge=1, le=100),
):
    rows = (await db.execute(
        select(AdminAuditLog).order_by(desc(AdminAuditLog.created_at)).limit(limit)
    )).scalars().all()

    return [{
        "id": row.id,
        "admin_id": row.admin_id,
        "action": row.action,
        "entity": row.entity,
        "details": row.details,
        "created_at": row.created_at.isoformat() if row.created_at else None,
    } for row in rows]


@router.get("/security")
async def security_info(admin_id: int = Depends(require_admin)):
    return {
        "current_admin": admin_id,
        "authorized_admin_count": len(settings.admins),
        "authentication": "Telegram WebApp initData",
        "admin_access": "restricted",
    }


# ==========================================
# CATALOG MANAGEMENT
# ==========================================

CATALOG_SETTING_KEY = "catalog_config"
DEFAULT_CATALOG = {
    "premium_prices": {"1": 0, "3": 0, "6": 0, "12": 0},
    "gifts": [],
    "boost_price_uzs": 0,
}


class PremiumPricesUpdate(BaseModel):
    prices: dict[str, int]


class BoostPriceUpdate(BaseModel):
    price_uzs: int = Field(ge=0, le=100000000)


class GiftCreate(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    telegram_id: Optional[str] = Field(default=None, max_length=100)
    price_uzs: int = Field(ge=0, le=1000000000)
    price_stars: int = Field(default=0, ge=0, le=1000000)


class GiftUpdate(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    telegram_id: Optional[str] = Field(default=None, max_length=100)
    price_uzs: int = Field(ge=0, le=1000000000)
    price_stars: Optional[int] = Field(default=None, ge=0, le=1000000)
    active: bool


async def read_catalog_config(db: AsyncSession) -> dict:
    row = (await db.execute(
        select(AdminSetting).where(AdminSetting.key == CATALOG_SETTING_KEY)
    )).scalar_one_or_none()

    if row is None:
        return {
            "premium_prices": dict(DEFAULT_CATALOG["premium_prices"]),
            "gifts": [],
            "boost_price_uzs": 0,
        }

    try:
        data = json.loads(row.value)
    except (TypeError, ValueError):
        data = {}

    if not isinstance(data, dict):
        data = {}

    prices = data.get("premium_prices", {})
    gifts = data.get("gifts", [])

    if not isinstance(prices, dict):
        prices = {}
    if not isinstance(gifts, list):
        gifts = []

    clean_prices = {}
    for months in ("1", "3", "6", "12"):
        try:
            clean_prices[months] = max(0, min(1000000000, int(prices.get(months, 0))))
        except (TypeError, ValueError):
            clean_prices[months] = 0

    try:
        boost_price = max(0, min(100000000, int(data.get("boost_price_uzs", 0))))
    except (TypeError, ValueError):
        boost_price = 0

    return {
        "premium_prices": clean_prices,
        "gifts": [gift for gift in gifts if isinstance(gift, dict)],
        "boost_price_uzs": boost_price,
    }


async def save_catalog_config(db: AsyncSession, config: dict) -> None:
    row = (await db.execute(
        select(AdminSetting).where(AdminSetting.key == CATALOG_SETTING_KEY)
    )).scalar_one_or_none()

    value = json.dumps(config, ensure_ascii=False)

    if row is None:
        db.add(AdminSetting(key=CATALOG_SETTING_KEY, value=value))
    else:
        row.value = value


@router.get("/catalog")
async def get_admin_catalog(
    admin_id: int = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    return await read_catalog_config(db)


@router.put("/catalog/premium")
async def update_premium_catalog(
    payload: PremiumPricesUpdate,
    admin_id: int = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    if set(payload.prices) not in ({"3", "6", "12"}, {"1", "3", "6", "12"}):
        raise HTTPException(status_code=400, detail="1, 3, 6 va 12 oylik narxlarni kiriting.")

    config = await read_catalog_config(db)

    # Eski frontend 1 oylik narx yubormasa,
    # mavjud narxni yo'qotmaymiz.
    prices = dict(config["premium_prices"])

    for months, price in payload.prices.items():
        if isinstance(price, bool) or not isinstance(price, int) or not 0 <= price <= 1000000000:
            raise HTTPException(status_code=400, detail="Narx 0 dan 1 milliard so‘mgacha bo‘lishi kerak.")
        prices[months] = price

    config["premium_prices"] = prices
    await save_catalog_config(db, config)
    await write_audit(db, admin_id, "premium_prices_updated", "catalog", json.dumps(prices))
    await db.commit()

    return {"success": True, "premium_prices": prices}


@router.put("/catalog/boost")
async def update_boost_price(
    payload: BoostPriceUpdate,
    admin_id: int = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    config = await read_catalog_config(db)
    config["boost_price_uzs"] = payload.price_uzs
    await save_catalog_config(db, config)
    await write_audit(db, admin_id, "boost_price_updated", "catalog", str(payload.price_uzs))
    await db.commit()

    return {"success": True, "boost_price_uzs": payload.price_uzs}


@router.post("/catalog/gifts", status_code=201)
async def create_catalog_gift(
    payload: GiftCreate,
    admin_id: int = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    config = await read_catalog_config(db)

    if len(config["gifts"]) >= 100:
        raise HTTPException(status_code=400, detail="Gift katalogida 100 tadan ortiq tur bo‘lishi mumkin emas.")

    name = payload.name.strip()
    if not name:
        raise HTTPException(status_code=400, detail="Gift nomini kiriting.")

    gift = {
        "id": secrets.token_hex(8),
        "name": name,
        "telegram_id": (payload.telegram_id or "").strip() or None,
        "price_uzs": payload.price_uzs,
        "price_stars": payload.price_stars,
        "active": payload.price_uzs > 0,
    }

    config["gifts"].append(gift)
    await save_catalog_config(db, config)
    await write_audit(db, admin_id, "gift_created", "catalog", f"{name} ({gift['id']})")
    await db.commit()

    return {"success": True, "gift": gift}


@router.put("/catalog/gifts/{gift_id}")
async def update_catalog_gift(
    gift_id: str,
    payload: GiftUpdate,
    admin_id: int = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    config = await read_catalog_config(db)
    gift = next((item for item in config["gifts"] if item.get("id") == gift_id), None)

    if gift is None:
        raise HTTPException(status_code=404, detail="Gift topilmadi.")

    name = payload.name.strip()
    if not name:
        raise HTTPException(status_code=400, detail="Gift nomini kiriting.")

    gift.update({
        "name": name,
        "telegram_id": (payload.telegram_id or "").strip() or None,
        "price_uzs": payload.price_uzs,
        "price_stars": (
            payload.price_stars
            if payload.price_stars is not None
            else int(gift.get("price_stars") or 0)
        ),
        "active": bool(payload.active) and payload.price_uzs > 0,
    })

    await save_catalog_config(db, config)
    await write_audit(db, admin_id, "gift_updated", "catalog", f"{name} ({gift_id})")
    await db.commit()

    return {"success": True, "gift": gift}


@router.delete("/catalog/gifts/{gift_id}")
async def delete_catalog_gift(
    gift_id: str,
    admin_id: int = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    config = await read_catalog_config(db)
    before = len(config["gifts"])
    config["gifts"] = [item for item in config["gifts"] if item.get("id") != gift_id]

    if len(config["gifts"]) == before:
        raise HTTPException(status_code=404, detail="Gift topilmadi.")

    await save_catalog_config(db, config)
    await write_audit(db, admin_id, "gift_deleted", "catalog", gift_id)
    await db.commit()

    return {"success": True}


# ==========================================
# SETTINGS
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
        "settings": [{
            "key": row.key,
            "value": row.value,
            "updated_at": row.updated_at.isoformat() if row.updated_at else None,
        } for row in rows],
    }


def normalize_admin_setting(key: str, raw_value: str) -> str:
    allowed_keys = {
        "panel_title",
        "support_username",
        "maintenance_notice",
        "maintenance_mode",
    }

    if key not in allowed_keys:
        raise HTTPException(
            status_code=400,
            detail="Bu sozlamani o‘zgartirish mumkin emas.",
        )

    value = raw_value.strip()

    if key == "panel_title":
        if len(value) > 50:
            raise HTTPException(
                status_code=400,
                detail="Panel nomi 50 belgidan oshmasin.",
            )

    elif key == "support_username":
        value = value.lstrip("@")
        if value and not re.fullmatch(
            r"[A-Za-z][A-Za-z0-9_]{4,31}", value
        ):
            raise HTTPException(
                status_code=400,
                detail="Support username noto‘g‘ri.",
            )

    elif key == "maintenance_notice":
        if len(value) > 1000:
            raise HTTPException(
                status_code=400,
                detail="Xabar 1000 belgidan oshmasin.",
            )

    elif key == "maintenance_mode":
        value = value.lower()
        if value not in {"true", "false"}:
            raise HTTPException(
                status_code=400,
                detail="Texnik xizmat holati noto'g'ri.",
            )

    return value


@router.put("/settings")
async def update_admin_settings(
    payload: SettingsBatchUpdate,
    admin_id: int = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    if not payload.settings:
        raise HTTPException(
            status_code=400,
            detail="Saqlash uchun sozlamalar yuborilmadi.",
        )

    # Avval barcha qiymatlar tekshiriladi.
    normalized = {
        key: normalize_admin_setting(key, value)
        for key, value in payload.settings.items()
    }

    try:
        rows = (
            await db.execute(
                select(AdminSetting).where(
                    AdminSetting.key.in_(list(normalized))
                )
            )
        ).scalars().all()

        existing = {row.key: row for row in rows}

        for key, value in normalized.items():
            row = existing.get(key)

            if row is None:
                db.add(AdminSetting(key=key, value=value))
            else:
                row.value = value

            await write_audit(
                db,
                admin_id,
                "setting_updated",
                "settings",
                f"{key} updated",
            )

        # Barcha sozlamalar va audit yozuvlari bitta commitda saqlanadi.
        await db.commit()

    except Exception:
        await db.rollback()
        raise

    return {
        "success": True,
        "settings": normalized,
    }


@router.put("/settings/{key}")
async def update_admin_setting(
    key: str,
    payload: SettingUpdate,
    admin_id: int = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    value = normalize_admin_setting(key, payload.value)

    try:
        row = (
            await db.execute(
                select(AdminSetting).where(AdminSetting.key == key)
            )
        ).scalar_one_or_none()

        if row is None:
            db.add(AdminSetting(key=key, value=value))
        else:
            row.value = value

        await write_audit(
            db,
            admin_id,
            "setting_updated",
            "settings",
            f"{key} updated",
        )
        await db.commit()

    except Exception:
        await db.rollback()
        raise

    return {"success": True, "key": key, "value": value}


@router.get("/bot-balance")
async def get_bot_stars_balance(
    admin_id: int = Depends(require_admin),
):
    try:
        from .bot import bot
        balance = await bot.get_my_star_balance()
        return {
            "balance": int(balance.amount),
            "updated_at": datetime.now(timezone.utc).isoformat(),
        }
    except Exception:
        raise HTTPException(
            status_code=502,
            detail="Telegram Stars balansini olishda xatolik.",
        )


@router.post("/bot-balance/invoice")
async def create_bot_stars_topup_invoice(
    payload: BotStarsTopupCreate,
    admin_id: int = Depends(require_admin),
):
    try:
        from aiogram.types import LabeledPrice
        from .bot import bot, stars_topup_payload

        invoice_link = await bot.create_invoice_link(
            title="Bot Stars balansi",
            description=(
                f"Gift yuborish uchun botga {payload.amount} Stars qo‘shiladi."
            ),
            payload=stars_topup_payload(admin_id, payload.amount),
            provider_token="",
            currency="XTR",
            prices=[
                LabeledPrice(label="Stars", amount=payload.amount)
            ],
        )

        return {
            "success": True,
            "amount": payload.amount,
            "invoice_link": invoice_link,
        }
    except Exception:
        raise HTTPException(
            status_code=502,
            detail="Telegram Stars invoice yaratishda xatolik.",
        )
