import asyncio

from contextlib import asynccontextmanager

from fastapi import (
    Depends,
    FastAPI,
    Header,
    HTTPException,
    Request,
)

from fastapi.exception_handlers import (
    request_validation_exception_handler,
)

from fastapi.exceptions import RequestValidationError

from fastapi.middleware.cors import CORSMiddleware

from fastapi.responses import JSONResponse

from sqlalchemy import select, func

from sqlalchemy.exc import IntegrityError

from sqlalchemy.ext.asyncio import AsyncSession


from .config import get_settings

from .database import get_db, init_db

from .models import User, Order, UserAdminState

from .admin_api import router as admin_router

from .rate_limit import RateLimiter

from .schemas import TelegramAuthRequest, OrderCreate

from .security import (
    validate_telegram_init_data,
    TelegramAuthError,
)

from .bot import bot, dp, setup_commands

from .telegram_profile import USERNAME_RE, fetch_profile


# ==========================================
# APPLICATION LIFESPAN
# ==========================================

@asynccontextmanager
async def lifespan(app: FastAPI):

    await init_db()

    await setup_commands()

    bot_task = asyncio.create_task(
        dp.start_polling(bot)
    )

    try:
        yield

    finally:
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


# ==========================================
# RATE LIMITS
# ==========================================

api_limit = RateLimiter(120, 60)

order_limits = (
    RateLimiter(5, 60),
    RateLimiter(30, 3600),
)

profile_user_limit = RateLimiter(20, 60)

profile_total_limit = RateLimiter(120, 60)


# ==========================================
# CORS
# ==========================================

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=False,
    allow_methods=["GET", "POST", "PATCH", "PUT"],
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
# CURRENT TELEGRAM USER
# ==========================================

async def current_user(
    authorization: str | None = Header(default=None),
    db: AsyncSession = Depends(get_db),
) -> User:

    if not authorization or not authorization.startswith(
        "Bearer "
    ):
        raise HTTPException(
            status_code=401,
            detail="Avtorizatsiya talab qilinadi.",
        )

    token = authorization.removeprefix(
        "Bearer "
    ).strip()

    try:

        telegram_user = validate_telegram_init_data(
            token
        )

    except TelegramAuthError as exc:

        raise HTTPException(
            status_code=401,
            detail=str(exc),
        ) from exc

        blocked = await db.execute(
        select(UserAdminState).where(
            UserAdminState.telegram_id == int(telegram_user["id"]),
            UserAdminState.is_blocked.is_(True),
        )
    )

    if blocked.scalar_one_or_none():
        raise HTTPException(
            status_code=403,
            detail="Hisobingiz administrator tomonidan bloklangan.",
        )
    api_limit.check(
        int(telegram_user["id"])
    )

    result = await db.execute(
        select(User).where(
            User.telegram_id == int(
                telegram_user["id"]
            )
        )
    )

    user = result.scalar_one_or_none()

    if user is None:

        user = User(
            telegram_id=int(
                telegram_user["id"]
            ),
            username=telegram_user.get("username"),
            first_name=(
                telegram_user.get("first_name")
                or "Telegram user"
            ),
        )

        db.add(user)

        try:

            await db.commit()

        except IntegrityError:

            await db.rollback()

            result = await db.execute(
                select(User).where(
                    User.telegram_id == int(
                        telegram_user["id"]
                    )
                )
            )

            return result.scalar_one()

        await db.refresh(user)

    else:

        user.username = telegram_user.get(
            "username"
        )

        user.first_name = (
            telegram_user.get("first_name")
            or user.first_name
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

        data = validate_telegram_init_data(
            payload.init_data
        )

    except TelegramAuthError as exc:

        raise HTTPException(
            status_code=401,
            detail=str(exc),
        ) from exc

        blocked = await db.execute(
        select(UserAdminState).where(
            UserAdminState.telegram_id == int(data["id"]),
            UserAdminState.is_blocked.is_(True),
        )
    )

    if blocked.scalar_one_or_none():
        raise HTTPException(
            status_code=403,
            detail="Hisobingiz administrator tomonidan bloklangan.",
        )
    api_limit.check(int(data["id"]))

    result = await db.execute(
        select(User).where(
            User.telegram_id == int(data["id"])
        )
    )

    user = result.scalar_one_or_none()

    if user is None:

        user = User(
            telegram_id=int(data["id"]),
            username=data.get("username"),
            first_name=(
                data.get("first_name")
                or "Telegram user"
            ),
        )

        db.add(user)

    else:

        user.username = data.get("username")

        user.first_name = (
            data.get("first_name")
            or user.first_name
        )

    try:

        await db.commit()

    except IntegrityError:

        await db.rollback()

        result = await db.execute(
            select(User).where(
                User.telegram_id == int(data["id"])
            )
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
async def catalog():

    return {
        "currency": "UZS",
        "stars_price_uzs": settings.stars_price_uzs,
        "products": [
            {
                "id": "stars",
                "title": "Telegram Stars",
                "available": True,
            },
            {
                "id": "premium",
                "title": "Telegram Premium",
                "available": True,
            },
            {
                "id": "gift",
                "title": "Telegram Gift",
                "available": True,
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

    amount = 0
    status = "pending"
    note = None

    if payload.product == "stars":

        amount = (
            payload.quantity
            * settings.stars_price_uzs
        )

        status = "pending_payment"

        note = (
            "To‘lov provayderi va yetkazib "
            "berish integratsiyasi ulanmagan."
        )

    elif payload.product == "premium":

        note = (
            f"Telegram Premium muddati: "
            f"{payload.duration_months} oy."
        )

    elif payload.product == "gift":

        note = f"Gift turi: {payload.gift_type}."

    elif payload.product == "boost":

        note = f"Boost miqdori: {payload.quantity}."

    order = Order(
        user_id=user.id,
        product=payload.product,
        target=payload.target,
        quantity=payload.quantity,
        amount_uzs=amount,
        status=status,
        note=note,
    )

    db.add(order)

    await db.commit()

    await db.refresh(order)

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
            "created_at": (
                order.created_at.isoformat()
            ),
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
