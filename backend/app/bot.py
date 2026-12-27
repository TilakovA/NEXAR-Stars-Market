
import asyncio
import logging

from aiogram import Bot, Dispatcher
from aiogram.filters import Command
from aiogram.types import (
    Message,
    CallbackQuery,
    InlineKeyboardMarkup,
    InlineKeyboardButton,
    WebAppInfo,
    BotCommand,
    BotCommandScopeAllPrivateChats,
)

from sqlalchemy import select, func, update

from .config import get_settings
from .database import SessionLocal, init_db
from .models import User, Order, UserAdminState


logging.basicConfig(level=logging.INFO)

settings = get_settings()

bot = Bot(token=settings.bot_token)
dp = Dispatcher()


# ==========================================
# ADMIN TEKSHIRUVI
# ==========================================

def is_admin(user_id: int) -> bool:
    return user_id in settings.admins


# ==========================================
# FOYDALANUVCHI BLOKLANGANINI TEKSHIRISH
# ==========================================

async def is_user_blocked(user_id: int) -> bool:
    # Administrator o'zini bloklab qo'ymasligi uchun
    if is_admin(user_id):
        return False

    async with SessionLocal() as session:
        result = await session.execute(
            select(UserAdminState).where(
                UserAdminState.telegram_id == user_id,
                UserAdminState.is_blocked.is_(True),
            )
        )

        return result.scalar_one_or_none() is not None


async def reject_if_blocked(message: Message) -> bool:
    if not message.from_user:
        return False

    if await is_user_blocked(message.from_user.id):
        await message.answer(
            "⛔ Hisobingiz administrator tomonidan bloklangan."
        )
        return True

    return False


# ==========================================
# TELEGRAM KOMANDALAR MENYUSI
# ==========================================

async def setup_commands():
    commands = [
        BotCommand(
            command="start",
            description="Botni ishga tushirish",
        ),
        BotCommand(
            command="help",
            description="Yordam va foydalanish qo‘llanmasi",
        ),
        BotCommand(
            command="admin",
            description="Admin panel",
        ),
    ]

    await bot.set_my_commands(
        commands=commands,
        scope=BotCommandScopeAllPrivateChats(),
    )

    logging.info("Bot komandalar menyusi yangilandi.")


# ==========================================
# MARKET TUGMASI
# ==========================================

def market_keyboard():
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="🛍 Marketni ochish",
                    web_app=WebAppInfo(
                        url=settings.webapp_url
                    ),
                )
            ]
        ]
    )


# ==========================================
# ADMIN MENYUSI
# ==========================================

def admin_keyboard():
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="🛠 Admin panelni ochish",
                    web_app=WebAppInfo(
                        url="https://tilakova.github.io/NEXAR-Stars-Market/admin.html"
                    ),
                )
            ],
            [
                InlineKeyboardButton(
                    text="📊 Statistika",
                    callback_data="admin:stats",
                ),
                InlineKeyboardButton(
                    text="📦 Buyurtmalar",
                    callback_data="admin:orders",
                ),
            ],
            [
                InlineKeyboardButton(
                    text="👥 Foydalanuvchilar",
                    callback_data="admin:users",
                ),
                InlineKeyboardButton(
                    text="⏳ Kutilayotganlar",
                    callback_data="admin:pending",
                ),
            ],
            [
                InlineKeyboardButton(
                    text="❌ Test buyurtmalarini rad etish",
                    callback_data="admin:reject_test",
                )
            ],
            [
                InlineKeyboardButton(
                    text="🔄 Yangilash",
                    callback_data="admin:refresh",
                )
            ],
        ]
    )


# ==========================================
# ADMIN PANEL MATNI
# ==========================================

async def admin_dashboard():
    async with SessionLocal() as session:
        users_count = (
            await session.execute(
                select(func.count(User.id))
            )
        ).scalar_one()

        orders_count = (
            await session.execute(
                select(func.count(Order.id))
            )
        ).scalar_one()

        pending_count = (
            await session.execute(
                select(func.count(Order.id)).where(
                    Order.status.in_([
                        "pending",
                        "pending_payment",
                    ])
                )
            )
        ).scalar_one()

        completed_count = (
            await session.execute(
                select(func.count(Order.id)).where(
                    Order.status == "completed"
                )
            )
        ).scalar_one()

        cancelled_count = (
            await session.execute(
                select(func.count(Order.id)).where(
                    Order.status == "cancelled"
                )
            )
        ).scalar_one()

    return (
        "🛠 NEXAR STARS MARKET — ADMIN\n\n"
        f"👥 Foydalanuvchilar: {users_count}\n"
        f"📦 Jami buyurtmalar: {orders_count}\n"
        f"⏳ Kutilayotgan: {pending_count}\n"
        f"✅ Bajarilgan: {completed_count}\n"
        f"❌ Bekor qilingan: {cancelled_count}\n\n"
        "Kerakli bo‘limni tanlang:"
    )


# ==========================================
# /START
# ==========================================

# ==========================================
# MAJBURIY KANAL OBUNASI
# ==========================================

REQUIRED_CHANNELS = (
    "@NexarUz_rasmiy",
    "@Developer_Premium_Service",
)


def subscription_keyboard():
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(
                text="📢 1-Kanalga obuna bo‘lish",
                url="https://t.me/NexarUz_rasmiy",
            )],
            [InlineKeyboardButton(
                text="💎 2-Kanalga obuna bo‘lish",
                url="https://t.me/Developer_Premium_Service",
            )],
            [InlineKeyboardButton(
                text="✅ OBUNANI TEKSHIRISH",
                callback_data="subscription:check",
            )],
        ]
    )


async def is_subscribed(bot, user_id: int) -> bool:
    for channel in REQUIRED_CHANNELS:
        try:
            member = await bot.get_chat_member(
                chat_id=channel,
                user_id=user_id,
            )
            status = getattr(member.status, "value", member.status)

            if status in ("member", "administrator", "creator"):
                continue

            if status == "restricted" and getattr(member, "is_member", False):
                continue

            return False
        except Exception:
            logging.exception("Obunani tekshirish xatosi: %s", channel)
            return False

    return True


async def send_market_welcome(message: Message):
    first_name = message.from_user.first_name or "foydalanuvchi"

    await message.answer(
        f"🌟 NEXAR STARS MARKET\n\n"
        f"Assalomu alaykum, {first_name}! 👋\n\n"
        "NEXAR Stars Market'ga xush kelibsiz!\n\n"
        "Telegram Stars va boshqa xizmatlar "
        "uchun quyidagi tugmani bosing.\n\n"
        "❓ Yordam kerak bo‘lsa /help "
        "buyrug‘idan foydalaning.",
        reply_markup=market_keyboard(),
    )


async def send_subscription_required(message: Message):
    await message.answer(
        "🌟 <b>NEXAR STARS MARKET</b>\n\n"
        "Marketdan foydalanish uchun quyidagi "
        "kanallarga obuna bo‘lishingiz kerak. 👇\n\n"
        "1️⃣ Birinchi kanalga obuna bo‘ling.\n"
        "2️⃣ Ikkinchi kanalga obuna bo‘ling.\n"
        "3️⃣ «OBUNANI TEKSHIRISH» tugmasini bosing.\n\n"
        "✅ Obuna tasdiqlangach, Market ochiladi!",
        reply_markup=subscription_keyboard(),
        parse_mode="HTML",
    )


# ==========================================
# /START
# ==========================================
@dp.message(Command("start"))
async def start(message: Message):
    if message.chat.type != "private":
        await message.answer(
            "Do‘konni ochish uchun botga "
            "shaxsiy chatda /start yozing."
        )
        return

    if not message.from_user:
        return

    if await reject_if_blocked(message):
        return

    if not await is_subscribed(message.bot, message.from_user.id):
        await send_subscription_required(message)
        return

    await send_market_welcome(message)


# ==========================================
# OBUNANI TEKSHIRISH
# ==========================================
@dp.callback_query(lambda c: c.data == "subscription:check")
async def check_subscription(callback: CallbackQuery):
    if not await is_subscribed(callback.bot, callback.from_user.id):
        await callback.answer(
            "❌ Ikkala kanalga ham obuna bo‘ling!",
            show_alert=True,
        )
        return

    await callback.answer("✅ Obuna tasdiqlandi!")

    if callback.message:
        await callback.message.answer(
            "🎉 Tabriklaymiz! Obunangiz tasdiqlandi."
        )
        await send_market_welcome(callback.message)


@dp.message(Command("help"))
async def help_command(message: Message):
    if not message.from_user:
        return

    if await reject_if_blocked(message):
        return

    text = (
        "❓ NEXAR STARS MARKET — YORDAM\n\n"
        "🛍 Botdan qanday foydalaniladi?\n\n"
        "1. /start buyrug‘ini yuboring.\n"
        "2. «Marketni ochish» tugmasini bosing.\n"
        "3. Kerakli xizmatni tanlang.\n"
        "4. Telegram username kiriting.\n"
        "5. Kerakli miqdorni belgilang.\n"
        "6. Buyurtma ma’lumotlarini tekshiring.\n\n"
        "📋 ASOSIY BUYRUQLAR\n\n"
        "/start — Botni ishga tushirish\n"
        "/help — Yordam olish\n"
        "⭐ NEXAR Stars Market"
    )

    if message.chat.type == "private":
        await message.answer(
            text,
            reply_markup=market_keyboard(),
        )
    else:
        await message.answer(
            text + "\n\n"
            "Marketni ochish uchun botga "
            "shaxsiy chatda yozing."
        )


# ==========================================
# /ADMIN
# ==========================================

@dp.message(Command("admin"))
async def admin(message: Message):
    if not message.from_user:
        return

    if not is_admin(message.from_user.id):
        await message.answer(
            "⛔ Bu buyruq faqat administratorlar uchun."
        )
        return

    await message.answer(
        await admin_dashboard(),
        reply_markup=admin_keyboard(),
    )


# ==========================================
# ADMIN CALLBACK TEKSHIRUVI
# ==========================================

async def check_admin_callback(
    callback: CallbackQuery,
) -> bool:
    if (
        not callback.from_user
        or not is_admin(callback.from_user.id)
    ):
        await callback.answer(
            "⛔ Ruxsat yo‘q.",
            show_alert=True,
        )
        return False

    return True


# ==========================================
# ADMIN STATISTIKA
# ==========================================

@dp.callback_query(
    lambda c: c.data == "admin:stats"
)
async def admin_stats(callback: CallbackQuery):
    if not await check_admin_callback(callback):
        return

    await callback.answer()

    await callback.message.edit_text(
        await admin_dashboard(),
        reply_markup=admin_keyboard(),
    )


@dp.callback_query(
    lambda c: c.data == "admin:refresh"
)
async def admin_refresh(callback: CallbackQuery):
    if not await check_admin_callback(callback):
        return

    await callback.answer("Yangilandi.")

    await callback.message.edit_text(
        await admin_dashboard(),
        reply_markup=admin_keyboard(),
    )


# ==========================================
# ADMIN BUYURTMALAR RO‘YXATI
# ==========================================

@dp.callback_query(
    lambda c: c.data == "admin:orders"
)
async def admin_orders(callback: CallbackQuery):
    if not await check_admin_callback(callback):
        return

    async with SessionLocal() as session:
        result = await session.execute(
            select(Order)
            .order_by(Order.created_at.desc())
            .limit(10)
        )

        orders = result.scalars().all()

    if not orders:
        text = "📦 Hozircha buyurtmalar mavjud emas."
    else:
        lines = ["📦 SO‘NGGI 10 TA BUYURTMA\n"]

        for order in orders:
            lines.append(
                f"🆔 #{order.id}\n"
                f"📌 Xizmat: {order.product}\n"
                f"👤 Nishon: {order.target}\n"
                f"🔢 Miqdor: {order.quantity}\n"
                f"💰 Summa: {order.amount_uzs:,} so‘m\n"
                f"📍 Holat: {order.status}\n"
            )

        text = "\n".join(lines)

    await callback.answer()

    await callback.message.edit_text(
        text,
        reply_markup=InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text="⬅️ Admin menyusi",
                        callback_data="admin:refresh",
                    )
                ]
            ]
        ),
    )


# ==========================================
# KUTILAYOTGAN BUYURTMALAR
# ==========================================

@dp.callback_query(
    lambda c: c.data == "admin:pending"
)
async def admin_pending(callback: CallbackQuery):
    if not await check_admin_callback(callback):
        return

    async with SessionLocal() as session:
        result = await session.execute(
            select(Order)
            .where(
                Order.status.in_([
                    "pending",
                    "pending_payment",
                ])
            )
            .order_by(Order.created_at.desc())
            .limit(15)
        )

        orders = result.scalars().all()

    if not orders:
        text = "⏳ Kutilayotgan buyurtmalar yo‘q."
    else:
        lines = ["⏳ KUTILAYOTGAN BUYURTMALAR\n"]

        for order in orders:
            lines.append(
                f"🆔 #{order.id} | {order.product}\n"
                f"👤 {order.target}\n"
                f"💰 {order.amount_uzs:,} so‘m\n"
                f"📍 {order.status}\n"
            )

        text = "\n".join(lines)

    await callback.answer()

    await callback.message.edit_text(
        text,
        reply_markup=InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text="⬅️ Admin menyusi",
                        callback_data="admin:refresh",
                    )
                ]
            ]
        ),
    )


# ==========================================
# FOYDALANUVCHILAR STATISTIKASI
# ==========================================

@dp.callback_query(
    lambda c: c.data == "admin:users"
)
async def admin_users(callback: CallbackQuery):
    if not await check_admin_callback(callback):
        return

    async with SessionLocal() as session:
        result = await session.execute(
            select(User)
            .order_by(User.created_at.desc())
            .limit(10)
        )

        users = result.scalars().all()

        total = (
            await session.execute(
                select(func.count(User.id))
            )
        ).scalar_one()

    lines = [
        "👥 FOYDALANUVCHILAR",
        f"Jami: {total}",
        "",
    ]

    for user in users:
        username = (
            f"@{user.username}"
            if user.username
            else "Username yo‘q"
        )

        lines.append(
            f"👤 {user.first_name}\n"
            f"🆔 {user.telegram_id}\n"
            f"📱 {username}\n"
            f"💳 {user.balance_uzs:,} so‘m\n"
        )

    await callback.answer()

    await callback.message.edit_text(
        "\n".join(lines),
        reply_markup=InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text="⬅️ Admin menyusi",
                        callback_data="admin:refresh",
                    )
                ]
            ]
        ),
    )


# ==========================================
# TEST BUYURTMALARINI RAD ETISH
# ==========================================

@dp.callback_query(
    lambda c: c.data == "admin:reject_test"
)
async def reject_test_prompt(callback: CallbackQuery):
    if not await check_admin_callback(callback):
        return

    async with SessionLocal() as session:
        count = (
            await session.execute(
                select(func.count(Order.id)).where(
                    Order.status.in_([
                        "pending",
                        "pending_payment",
                    ])
                )
            )
        ).scalar_one()

    await callback.answer()

    if count == 0:
        await callback.message.edit_text(
            "✅ Rad etish uchun kutilayotgan "
            "buyurtmalar yo‘q.",
            reply_markup=InlineKeyboardMarkup(
                inline_keyboard=[
                    [
                        InlineKeyboardButton(
                            text="⬅️ Admin menyusi",
                            callback_data="admin:refresh",
                        )
                    ]
                ]
            ),
        )
        return

    await callback.message.edit_text(
        "⚠️ BUYURTMALARNI RAD ETISH\n\n"
        f"⏳ Kutilayotgan buyurtmalar: {count}\n\n"
        "Tasdiqlasangiz, pending va "
        "pending_payment holatidagi barcha "
        "buyurtmalar cancelled holatiga o‘tadi.\n\n"
        "✅ Bajarilgan buyurtmalar o‘zgarmaydi.\n"
        "🗑 Buyurtmalar bazadan o‘chirilmaydi.\n\n"
        "Davom etamizmi?",
        reply_markup=InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text="❌ Ha, rad etish",
                        callback_data="admin:reject_confirm",
                    )
                ],
                [
                    InlineKeyboardButton(
                        text="⬅️ Ortga",
                        callback_data="admin:refresh",
                    )
                ],
            ]
        ),
    )


@dp.callback_query(
    lambda c: c.data == "admin:reject_confirm"
)
async def reject_test_confirm(callback: CallbackQuery):
    if not await check_admin_callback(callback):
        return

    async with SessionLocal() as session:
        result = await session.execute(
            update(Order)
            .where(
                Order.status.in_([
                    "pending",
                    "pending_payment",
                ])
            )
            .values(status="cancelled")
        )

        rejected_count = result.rowcount or 0

        await session.commit()

    await callback.answer(
        f"{rejected_count} ta buyurtma rad etildi.",
        show_alert=True,
    )

    await callback.message.edit_text(
        "✅ BUYURTMALAR RAD ETILDI\n\n"
        f"❌ Rad etilgan buyurtmalar: {rejected_count}\n\n"
        "Buyurtmalar bazada saqlanib qoldi.",
        reply_markup=admin_keyboard(),
    )


# ==========================================
# BOTNI ISHGA TUSHIRISH
# ==========================================

async def main():
    await init_db()
    await setup_commands()
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
