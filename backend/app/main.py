
import asyncio
from contextlib import asynccontextmanager

from fastapi import (
    Depends,
    FastAPI,
    Header,
    HTTPException,
    Request,
)
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from sqlalchemy import select, func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from .config import get_settings
from .database import get_db, init_db, SessionLocal
from .models import User, Order, UserAdminState, AdminSetting, PremiumDelivery
from .admin_api import router as admin_router, read_catalog_config
from .premium_emoji import router as premium_emoji_router
from .gift_stickers import router as gift_stickers_router
from . import gifts, payments, premium_delivery, premium_payments
from .rate_limit import RateLimiter
from .schemas import TelegramAuthRequest, OrderCreate, TopupCreate
from .security import validate_telegram_init_data, TelegramAuthError
from .bot import (
    bot, dp, setup_commands, notify_order_created,
    notify_manual_premium_order, notify_manual_paid_order,
)
from .telegram_profile import USERNAME_RE, fetch_profile


# ==========================================
# APPLICATION LIFESPAN
# ==========================================

@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()
    await setup_commands()

    bot_task = asyncio.create_task(dp.start_polling(bot))
    gift_task = asyncio.create_task(gifts.reconcile_forever(bot))
    premium_task = asyncio.create_task(premium_delivery.reconcile_forever(bot))

    try:
        yield
    finally:
        gift_task.cancel()
        premium_task.cancel()
        await dp.stop_polling()
        await bot_task


# ==========================================
# FASTAPI APPLICATION
# ==========================================

app = FastAPI(
    title="NEXAR Stars Market API",
    version="0.2.0",
    lifespan=lifespan,
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
)

settings = get_settings()
app.include_router(admin_router)
app.include_router(premium_emoji_router)
app.include_router(gift_stickers_router)


@app.middleware("http")
async def maintenance_guard(request: Request, call_next):
    path = request.url.path

    # Admin panel, katalog va CORS preflight ochiq qoladi.
    if (
        request.method != "OPTIONS"
        and path.startswith("/api/")
        and not path.startswith("/api/admin/")
        and path != "/api/catalog"
    ):
        async with SessionLocal() as session:
            result = await session.execute(
                select(AdminSetting).where(
                    AdminSetting.key.in_([
                        "maintenance_mode",
                        "maintenance_notice",
                    ])
                )
            )
            rows = {
                row.key: row.value
                for row in result.scalars().all()
            }

        if rows.get("maintenance_mode", "").strip().lower() == "true":
            notice = rows.get("maintenance_notice", "").strip()
            if not notice:
                notice = (
                    "NEXAR STARS MARKET vaqtincha texnik xizmatda. "
                    "Iltimos, keyinroq qayta urinib ko'ring."
                )

            return JSONResponse(
                status_code=503,
                content={
                    "maintenance": True,
                    "detail": notice,
                },
            )

    return await call_next(request)


# ==========================================
# RATE LIMITS
# ==========================================

api_limit = RateLimiter(120, 60)

order_limits = (
    RateLimiter(5, 60),
    RateLimiter(30, 3600),
)

topup_limit = RateLimiter(5, 60)

profile_user_limit = RateLimiter(20, 60)
profile_total_limit = RateLimiter(120, 60)


# ==========================================
# CORS
# ==========================================

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=False,
    allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE"],
    allow_headers=[
        "Authorization",
        "Content-Type",
    ],
)


# ==========================================
# VALIDATION ERROR HANDLER
# ==========================================

@app.exception_handler(RequestValidationError)
async def validation_error(
    request: Request,
    exc: RequestValidationError,
):
    try:
        return await request_validation_exception_handler(
            request,
            exc,
        )
    except UnicodeEncodeError:
        return JSONResponse(
            status_code=422,
            content={
                "detail": "So‘rovda noto‘g‘ri belgilar bor."
            },
        )


# ==========================================
# BLOCKED USER CHECK
# ==========================================

async def ensure_user_not_blocked(
    telegram_id: int,
    db: AsyncSession,
) -> None:
    result = await db.execute(
        select(UserAdminState).where(
            UserAdminState.telegram_id == telegram_id,
            UserAdminState.is_blocked.is_(True),
        )
    )

    if result.scalar_one_or_none():
        raise HTTPException(
            status_code=403,
            detail="Hisobingiz administrator tomonidan bloklangan.",
        )


# ==========================================
# CURRENT TELEGRAM USER
# ==========================================

async def current_user(
    authorization: str | None = Header(default=None),
    db: AsyncSession = Depends(get_db),
) -> User:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(
            status_code=401,
            detail="Avtorizatsiya talab qilinadi.",
        )

    token = authorization.removeprefix("Bearer ").strip()

    try:
        telegram_user = validate_telegram_init_data(token)
    except TelegramAuthError as exc:
        raise HTTPException(
            status_code=401,
            detail=str(exc),
        ) from exc

    telegram_id = int(telegram_user["id"])

    await ensure_user_not_blocked(telegram_id, db)
    api_limit.check(telegram_id)

    result = await db.execute(
        select(User).where(User.telegram_id == telegram_id)
    )
    user = result.scalar_one_or_none()

    if user is None:
        user = User(
            telegram_id=telegram_id,
            username=telegram_user.get("username"),
            first_name=telegram_user.get("first_name") or "Telegram user",
        )
        db.add(user)

        try:
            await db.commit()
        except IntegrityError:
            await db.rollback()

            result = await db.execute(
                select(User).where(User.telegram_id == telegram_id)
            )
            return result.scalar_one()

        await db.refresh(user)

    else:
        user.username = telegram_user.get("username")
        user.first_name = (
            telegram_user.get("first_name") or user.first_name
        )
        await db.commit()

    return user


# ==========================================
# HEALTH CHECK
# ==========================================

@app.get("/health")
async def health():
    return {
        "status": "ok",
        "service": "nexar-stars-market-api",
        "version": "0.2.0",
    }


# ==========================================
# TELEGRAM AUTHENTICATION
# ==========================================

@app.post("/api/auth/telegram")
async def telegram_login(
    payload: TelegramAuthRequest,
    db: AsyncSession = Depends(get_db),
):
    try:
        data = validate_telegram_init_data(payload.init_data)
    except TelegramAuthError as exc:
        raise HTTPException(
            status_code=401,
            detail=str(exc),
        ) from exc

    telegram_id = int(data["id"])

    await ensure_user_not_blocked(telegram_id, db)
    api_limit.check(telegram_id)

    result = await db.execute(
        select(User).where(User.telegram_id == telegram_id)
    )
    user = result.scalar_one_or_none()

    if user is None:
        user = User(
            telegram_id=telegram_id,
            username=data.get("username"),
            first_name=data.get("first_name") or "Telegram user",
        )
        db.add(user)
    else:
        user.username = data.get("username")
        user.first_name = data.get("first_name") or user.first_name

    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()

        result = await db.execute(
            select(User).where(User.telegram_id == telegram_id)
        )
        user = result.scalar_one()
    else:
        await db.refresh(user)

    return {
        "authenticated": True,
        "user": {
            "telegram_id": user.telegram_id,
            "username": user.username,
            "first_name": user.first_name,
            "balance_uzs": user.balance_uzs,
        },
    }


# ==========================================
# USER PROFILE
# ==========================================

@app.get("/api/me")
async def me(
    user: User = Depends(current_user),
):
    return {
        "telegram_id": user.telegram_id,
        "username": user.username,
        "first_name": user.first_name,
        "balance_uzs": user.balance_uzs,
    }


# ==========================================
# TELEGRAM PROFILE LOOKUP
# ==========================================

@app.get("/api/telegram-profile")
async def telegram_profile(
    username: str,
    user: User = Depends(current_user),
):
    handle = username.strip().removeprefix("@")

    if not USERNAME_RE.fullmatch(handle):
        raise HTTPException(
            status_code=400,
            detail="Username noto‘g‘ri.",
        )

    profile_user_limit.check(user.telegram_id)
    profile_total_limit.check("t.me")

    profile = await fetch_profile(handle)

    if profile is None:
        raise HTTPException(
            status_code=404,
            detail="Telegram profili topilmadi.",
        )

    return profile


# ==========================================
# CATALOG
# ==========================================

@app.get("/api/catalog")
async def catalog(
    db: AsyncSession = Depends(get_db),
):
    config = await read_catalog_config(db)
    premium_prices = config["premium_prices"]

    setting_rows = (await db.execute(
        select(AdminSetting).where(
            AdminSetting.key.in_([
                "panel_title",
                "support_username",
                "maintenance_notice",
                "maintenance_mode",
            ])
        )
    )).scalars().all()

    public_settings = {row.key: row.value for row in setting_rows}

    premium_options = [
        {
            "duration_months": months,
            "price_uzs": int(
                premium_prices.get(str(months), 0)
            ),
            "available": int(
                premium_prices.get(str(months), 0)
            ) > 0,
        }
        for months in (1, 3, 6, 12)
    ]

    active_gifts = [
        {
            "id": gift.get("id"),
            "name": gift.get("name"),
            "telegram_id": gift.get("telegram_id"),
            "price_uzs": int(gift.get("price_uzs", 0)),
            "price_stars": int(gift.get("price_stars") or 0),
            "active": True,
        }
        for gift in config["gifts"]
        if gift.get("active") is True
        and int(gift.get("price_uzs", 0) or 0) > 0
        # Telegram Gift ID'siz sovg'ani avtomatik yuborib bo'lmaydi.
        and str(gift.get("telegram_id") or "").strip()
    ]

    return {
        "currency": "UZS",
        "stars_price_uzs": settings.stars_price_uzs,
        "public_settings": {
            "panel_title": public_settings.get("panel_title", "").strip(),
            "support_username": public_settings.get("support_username", "").strip(),
            "maintenance_notice": public_settings.get("maintenance_notice", "").strip(),
            "maintenance_mode": (
                public_settings.get("maintenance_mode", "false").strip().lower() == "true"
            ),
        },
        "premium_options": premium_options,
        # Mini App shunga qarab xariddan oldin tasdiq so'raydi.
        "premium_payment": "balance",
        "stars_payment": "balance",
        # Boost narxi admin panelda kiritilgan bo'lsagina pul yechiladi.
        "boost_price_uzs": config["boost_price_uzs"],
        "boost_payment": "balance" if config["boost_price_uzs"] > 0 else None,
        "gifts": active_gifts,
        "products": [
            {
                "id": "stars",
                "title": "Telegram Stars",
                "available": True,
            },
            {
                "id": "premium",
                "title": "Telegram Premium",
                "available": any(
                    item["available"]
                    for item in premium_options
                ),
            },
            {
                "id": "gift",
                "title": "Telegram Gift",
                "available": bool(active_gifts),
            },
            {
                "id": "boost",
                "title": "Telegram Boost",
                "available": True,
            },
        ],
    }


# ==========================================
# CREATE ORDER
# ==========================================

@app.post("/api/orders", status_code=201)
async def create_order(
    payload: OrderCreate,
    user: User = Depends(current_user),
    db: AsyncSession = Depends(get_db),
):
    for limiter in order_limits:
        limiter.check(user.telegram_id)

    if payload.product == "stars":
        if settings.stars_price_uzs <= 0:
            raise HTTPException(
                status_code=400,
                detail="Stars hozircha sotilmayapti.",
            )

        return await paid_manual_order(
            db,
            user,
            payload,
            price=payload.quantity * settings.stars_price_uzs,
            note="Telegram Stars: balansdan to‘landi, admin yetkazadi.",
        )

    elif payload.product == "premium":
        config = await read_catalog_config(db)
        months = payload.duration_months

        price = int(
            config["premium_prices"].get(str(months), 0)
        )

        if price <= 0:
            raise HTTPException(
                status_code=400,
                detail="Bu Premium muddati hozircha mavjud emas.",
            )

        # rollback'dan keyin ORM obyektini o'qib bo'lmaydi.
        customer = (user.telegram_id, user.username, user.first_name)

        # Pul yechishdan oldin: avto yuborsa bo'ladimi?
        recipient_id, manual_reason = await premium_delivery.plan(
            db, bot, user, payload.target, months
        )

        def delivery(order_id: int):
            return PremiumDelivery(
                order_id=order_id,
                recipient_telegram_id=recipient_id,
                months=months,
                star_count=premium_delivery.STAR_COSTS[months],
                state="sending",
            )

        # Narx balansdan yechiladi, pul yetmasa buyurtma ochilmaydi.
        order, created = await premium_payments.purchase(
            db,
            user,
            price=price,
            target=payload.target,
            note=f"Telegram Premium muddati: {months} oy.",
            request_id=payload.request_id,
            attach=delivery if recipient_id is not None else None,
        )

        if created:
            await notify_order_created(customer[0], order)

            if recipient_id is not None:
                await premium_delivery.run(bot, order.id)
                await db.refresh(order)
            else:
                await notify_manual_premium_order(
                    order=order,
                    customer_telegram_id=customer[0],
                    customer_username=customer[1],
                    customer_name=customer[2],
                    months=months,
                    reason=manual_reason,
                )

        return order_response(order)

    elif payload.product == "gift":
        config = await read_catalog_config(db)

        gift = next(
            (
                item
                for item in config["gifts"]
                if item.get("id") == payload.gift_type
                and item.get("active") is True
            ),
            None,
        )

        if gift is None:
            raise HTTPException(
                status_code=400,
                detail="Tanlangan Gift hozircha mavjud emas.",
            )

        # Balansdan yechadi va sovg'ani o'sha zahoti yuboradi.
        order = await gifts.purchase(
            db,
            bot,
            user,
            gift=gift,
            target=payload.target,
            request_id=payload.request_id,
        )
        return order_response(order)

    # Qolgani: Boost.
    config = await read_catalog_config(db)
    unit_price = config["boost_price_uzs"]

    if unit_price > 0:
        return await paid_manual_order(
            db,
            user,
            payload,
            price=unit_price * payload.quantity,
            note=f"Boost miqdori: {payload.quantity}.",
        )

    # Boost narxi hali belgilanmagan: pul olinmaydi.
    order = Order(
        user_id=user.id,
        product=payload.product,
        target=payload.target,
        quantity=payload.quantity,
        amount_uzs=0,
        status="pending",
        note=(
            f"Boost miqdori: {payload.quantity}. To‘lov provayderi va "
            "yetkazib berish integratsiyasi ulanmagan."
        ),
    )

    db.add(order)
    await db.commit()
    await db.refresh(order)

    await notify_order_created(user.telegram_id, order)

    return order_response(order)


async def paid_manual_order(
    db: AsyncSession,
    user: User,
    payload: OrderCreate,
    *,
    price: int,
    note: str,
) -> dict:
    """Balansdan to'lanadigan, admin qo'lda bajaradigan buyurtma."""
    # Eski (keshda qolgan) ilova tasdiq so'ramaydi va raqam yubormaydi:
    # undan pul yechmaymiz.
    if not payload.request_id:
        raise HTTPException(
            status_code=400,
            detail="Ilovani yopib qayta oching va yana urinib ko‘ring.",
        )

    customer = (user.telegram_id, user.username, user.first_name)

    order, created = await premium_payments.purchase(
        db,
        user,
        price=price,
        product=payload.product,
        quantity=payload.quantity,
        target=payload.target,
        note=note,
        request_id=payload.request_id,
    )

    if created:
        await notify_order_created(customer[0], order)
        await notify_manual_paid_order(
            order=order,
            customer_telegram_id=customer[0],
            customer_username=customer[1],
            customer_name=customer[2],
        )

    return order_response(order)


def order_response(order: Order) -> dict:
    return {
        "id": order.id,
        "product": order.product,
        "target": order.target,
        "quantity": order.quantity,
        "amount_uzs": order.amount_uzs,
        "status": order.status,
        "note": order.note,
    }


# ==========================================
# BALANCE TOP-UP
# ==========================================

@app.post("/api/topups")
async def create_topup(
    payload: TopupCreate,
    user: User = Depends(current_user),
    db: AsyncSession = Depends(get_db),
):
    topup_limit.check(user.telegram_id)
    return await payments.start_topup(db, user.id, payload.amount)


# ==========================================
# ORDER HISTORY
# ==========================================

@app.get("/api/orders")
async def list_orders(
    user: User = Depends(current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(Order)
        .where(Order.user_id == user.id)
        .order_by(Order.created_at.desc())
        .limit(50)
    )

    orders = result.scalars().all()

    return [
        {
            "id": order.id,
            "product": order.product,
            "target": order.target,
            "quantity": order.quantity,
            "amount_uzs": order.amount_uzs,
            "status": order.status,
            "note": order.note,
            "created_at": order.created_at.isoformat(),
        }
        for order in orders
    ]


# ==========================================
# PUBLIC STATISTICS
# ==========================================

@app.get("/api/stats")
async def public_stats(
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(func.count(Order.id)).where(
            Order.status == "completed"
        )
    )

    completed = result.scalar_one()

    return {
        "completed_orders": completed,
    }
