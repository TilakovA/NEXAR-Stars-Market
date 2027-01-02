
import asyncio
import logging
import html
import re

from aiogram import BaseMiddleware, Bot, Dispatcher
from aiogram.filters import Command, CommandObject
from aiogram.types import (
    Message,
    CallbackQuery,
    InlineKeyboardMarkup,
    InlineKeyboardButton,
    WebAppInfo,
    BotCommand,
    BotCommandScopeAllPrivateChats,
    LabeledPrice,
    PreCheckoutQuery,
)

from sqlalchemy import select, func, update

from . import premium_delivery, premium_payments
from .config import get_settings
from .database import SessionLocal, init_db
from .models import User, Order, UserAdminState, AdminSetting, SupportMessage


logging.basicConfig(level=logging.INFO)

settings = get_settings()

bot = Bot(token=settings.bot_token)
dp = Dispatcher()


class MaintenanceMiddleware(BaseMiddleware):
    async def __call__(self, handler, event, data):
        user = getattr(event, "from_user", None)

        if user and not is_admin(user.id):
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
                        "🛠 NEXAR STARS MARKET texnik xizmatda.\n\n"
                        "Xizmatlar vaqtincha to'xtatilgan. "
                        "Iltimos, keyinroq qayta urinib ko'ring."
                    )

                if event.__class__.__name__ == "CallbackQuery":
                    await event.answer(notice, show_alert=True)
                elif hasattr(event, "answer"):
                    await event.answer(notice)

                return None

        return await handler(event, data)


dp.message.outer_middleware(MaintenanceMiddleware())
dp.callback_query.outer_middleware(MaintenanceMiddleware())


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
            command="orders",
            description="Buyurtmalarim tarixi",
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
                    web_app=WebAppInfo(url=settings.webapp_url),
                )
            ],
            [
                InlineKeyboardButton(
                    text="📦 Buyurtmalarim",
                    callback_data="user:orders",
                ),
                InlineKeyboardButton(
                    text="🎧 Yordam markazi",
                    callback_data="user:support",
                ),
            ],
        ]
    )



# ==========================================
# BUYURTMA XABARNOMALARI
# ==========================================

async def notify_order_created(telegram_id: int, order):
    try:
        await bot.send_message(
            chat_id=telegram_id,
            text=(
                "🛍 <b>Yangi buyurtmangiz qabul qilindi!</b>\n\n"
                f"🆔 Buyurtma: #{order.id}\n"
                f"📦 Xizmat: {html.escape(str(order.product))}\n"
                f"👤 Nishon: {html.escape(str(order.target))}\n"
                f"🔢 Miqdor: {order.quantity}\n"
                f"💰 Summa: {order.amount_uzs:,} so‘m\n"
                f"📍 Holat: {order.status}\n\n"
                "Buyurtma holati o‘zgarganda sizga xabar beramiz."
            ),
            parse_mode="HTML",
        )
    except Exception:
        logging.exception("Yangi buyurtma xabarnomasi yuborilmadi.")


async def notify_manual_premium_order(
    order,
    customer_telegram_id: int,
    customer_username: str | None,
    customer_name: str,
    months: int = 1,
    reason: str | None = None,
):
    username = (customer_username or "").strip().lstrip("@")

    if re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{4,31}", username):
        contact_url = f"https://t.me/{username}"
    else:
        contact_url = f"tg://user?id={customer_telegram_id}"

    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="👤 Mijozga yozish",
                    url=contact_url,
                )
            ]
        ]
    )

    message_text = (
        f"🌟 <b>YANGI {months} OYLIK PREMIUM BUYURTMASI</b>\n\n"
        f"🆔 Buyurtma: #{order.id}\n"
        f"🆔 Telegram ID: <code>{customer_telegram_id}</code>\n"
        f"📱 Username: @{html.escape(username or 'yo‘q')}\n"
        f"👤 Xaridor: {html.escape(customer_name or 'Telegram user')}\n"
        f"🎯 Qabul qiluvchi: @{html.escape(str(order.target))}\n"
        f"💰 Summa: {order.amount_uzs:,} so‘m\n"
        f"📦 Tarif: {months} oy\n"
        "✅ TO‘LANDI: mijoz balansidan yechildi.\n"
        "📍 Holat: ⏳ Admin tomonidan bajarilishi kerak.\n"
        + (f"⚠️ Sabab: {html.escape(reason)}\n" if reason else "")
        + "\n"
        "Premiumni mijozga olib bergach, admin paneldan "
        "buyurtmani bajarilgan deb belgilang."
    )

    for admin_id in settings.admins:
        try:
            await bot.send_message(
                chat_id=admin_id,
                text=message_text,
                parse_mode="HTML",
                reply_markup=keyboard,
            )
        except Exception:
            logging.exception(
                "Premium buyurtmasini adminga yuborib bo‘lmadi."
            )


async def notify_manual_paid_order(
    order,
    customer_telegram_id: int,
    customer_username: str | None,
    customer_name: str,
):
    """Balansdan to'langan Stars yoki Boost buyurtmasi: admin bajaradi."""
    username = (customer_username or "").strip().lstrip("@")

    if re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{4,31}", username):
        contact_url = f"https://t.me/{username}"
    else:
        contact_url = f"tg://user?id={customer_telegram_id}"

    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="👤 Mijozga yozish", url=contact_url)]
        ]
    )

    if order.product == "stars":
        title = "⭐ <b>YANGI STARS BUYURTMASI</b>"
        details = (
            f"🎯 Qabul qiluvchi: @{html.escape(str(order.target))}\n"
            f"⭐ Miqdor: {order.quantity}\n"
        )
    else:
        title = "🚀 <b>YANGI BOOST BUYURTMASI</b>"
        details = (
            f"🔗 Havola: {html.escape(str(order.target))}\n"
            f"🚀 Miqdor: {order.quantity}\n"
        )

    message_text = (
        f"{title}\n\n"
        f"🆔 Buyurtma: #{order.id}\n"
        f"🆔 Telegram ID: <code>{customer_telegram_id}</code>\n"
        f"📱 Username: @{html.escape(username or 'yo‘q')}\n"
        f"👤 Xaridor: {html.escape(customer_name or 'Telegram user')}\n"
        f"{details}"
        f"💰 Summa: {order.amount_uzs:,} so‘m\n"
        "✅ TO‘LANDI: mijoz balansidan yechildi.\n\n"
        "Bajargach, admin paneldan buyurtmani yakunlang. "
        "Bekor qilsangiz, pul mijozga qaytadi."
    )

    for admin_id in settings.admins:
        try:
            await bot.send_message(
                chat_id=admin_id,
                text=message_text,
                parse_mode="HTML",
                reply_markup=keyboard,
            )
        except Exception:
            logging.exception("Buyurtmani adminga yuborib bo‘lmadi.")


async def notify_order_status_changed(
    telegram_id: int,
    order_id: int,
    product: str,
    status: str,
    refunded_uzs: int = 0,
):
    labels = {
        "pending": "⏳ Kutilmoqda",
        "pending_payment": "💳 To‘lov kutilmoqda",
        "completed": "✅ Bajarildi",
        "cancelled": "❌ Bekor qilindi",
    }
    try:
        await bot.send_message(
            chat_id=telegram_id,
            text=(
                "🔔 <b>Buyurtma holati yangilandi!</b>\n\n"
                f"🆔 Buyurtma: #{order_id}\n"
                f"📦 Xizmat: {html.escape(str(product))}\n"
                f"📍 Yangi holat: {labels.get(status, status)}"
                + (
                    f"\n💰 {refunded_uzs:,} so‘m balansingizga qaytarildi."
                    if refunded_uzs else ""
                )
            ),
            parse_mode="HTML",
        )
    except Exception:
        logging.exception("Buyurtma status xabarnomasi yuborilmadi.")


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
                    text="❌ Test buyurtmalarini rad etish",
                    callback_data="admin:reject_test",
                )
            ],
            [
                InlineKeyboardButton(
                    text="👥 Foydalanuvchilar",
                    callback_data="admin:users",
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
        "Botdan foydalanish uchun 2 ta kanalga obuna bo‘ling. 👇\n\n"
        "1️⃣ 1-Kanalga obuna bo‘ling.\n"
        "2️⃣ 2-Kanalga obuna bo‘ling.\n\n"
        "✅ So‘ng obunani tekshiring!",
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


# ==========================================
# GIFT ID'LARI VA BOT STARS BALANSI (FAQAT ADMIN)
# ==========================================

STARS_TOPUP_MAX = 100000


def is_private_admin(message: Message) -> bool:
    return bool(
        message.from_user
        and message.chat.type == "private"
        and is_admin(message.from_user.id)
    )


def stars_topup_payload(admin_id: int, amount: int) -> str:
    return f"botstars:{admin_id}:{amount}"


@dp.message(Command("gifts"))
async def gifts_command(message: Message):
    if not is_private_admin(message):
        return

    try:
        available = await message.bot.get_available_gifts()
        balance = await message.bot.get_my_star_balance()
    except Exception:
        logging.exception("Gift ro‘yxatini olishda xato.")
        await message.answer(
            "Telegramdan ro‘yxatni olib bo‘lmadi. Keyinroq urinib ko‘ring."
        )
        return

    lines = [
        f"⭐ Bot balansi: <b>{balance.amount}</b> Stars",
        "ID ustiga bossangiz nusxalanadi. Uni admin paneldagi "
        "Gift katalogiga kiriting.",
        "",
    ]

    for gift in sorted(available.gifts, key=lambda item: item.star_count):
        notes = []

        if gift.upgrade_star_count is not None:
            notes.append("upgrade bo‘ladi")
        if gift.remaining_count is not None:
            notes.append(f"qoldi: {gift.remaining_count}")
        if gift.is_premium:
            notes.append("faqat Premium")

        extra = f" ({', '.join(notes)})" if notes else ""
        lines.append(
            f"{html.escape(gift.sticker.emoji or '🎁')} {gift.star_count} ⭐ — "
            f"<code>{html.escape(gift.id)}</code>{extra}"
        )

    # Telegram bitta xabarga 4096 belgigacha ruxsat beradi.
    part = ""

    for line in lines:
        if len(part) + len(line) > 3800:
            await message.answer(part, parse_mode="HTML")
            part = ""
        part += line + "\n"

    await message.answer(part, parse_mode="HTML")


@dp.message(Command("topup"))
async def topup_command(message: Message, command: CommandObject):
    if not is_private_admin(message):
        return

    raw = (command.args or "").strip()

    if not (raw.isascii() and raw.isdigit()) or not 1 <= int(raw) <= STARS_TOPUP_MAX:
        await message.answer(
            f"Yozilishi: /topup 500 (1 dan {STARS_TOPUP_MAX} gacha Stars)."
        )
        return

    amount = int(raw)

    await message.answer_invoice(
        title="Bot Stars balansi",
        description=f"Gift yuborish uchun botga {amount} Stars qo‘shiladi.",
        payload=stars_topup_payload(message.from_user.id, amount),
        currency="XTR",
        prices=[LabeledPrice(label="Stars", amount=amount)],
        provider_token="",
    )


@dp.pre_checkout_query()
async def approve_checkout(query: PreCheckoutQuery):
    # Faqat adminning o'ziga berilgan balans to'ldirish hisobi qabul qilinadi.
    valid = (
        query.currency == "XTR"
        and is_admin(query.from_user.id)
        and query.invoice_payload
        == stars_topup_payload(query.from_user.id, query.total_amount)
    )

    if valid:
        await query.answer(ok=True)
    else:
        await query.answer(ok=False, error_message="Bu to‘lov yaroqsiz.")


@dp.message(lambda message: message.successful_payment is not None)
async def payment_received(message: Message):
    payment = message.successful_payment
    logging.info(
        "Stars to‘lovi: %s XTR, charge=%s",
        payment.total_amount,
        payment.telegram_payment_charge_id,
    )

    tail = ""

    try:
        balance = await message.bot.get_my_star_balance()
        tail = f" Hozirgi balans: {balance.amount} ⭐"
    except Exception:
        logging.exception("Bot Stars balansini olib bo‘lmadi.")

    await message.answer(
        f"✅ {payment.total_amount} Stars bot balansiga qo‘shildi.{tail}"
    )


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
                f"👤 Nishon: {html.escape(str(order.target))}\n"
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
        orders = (await session.execute(
            select(Order)
            .where(
                Order.status.in_([
                    "pending",
                    "pending_payment",
                ]),
                # Avto yuborilayotgan Premium'ga tegilmaydi.
                Order.id.not_in(premium_delivery.open_order_ids()),
            )
            .order_by(Order.id)
            .with_for_update()
        )).scalars().all()

        refunds = []

        for order in orders:
            order.status = "cancelled"
            amount = await premium_payments.refund(session, order)

            if amount:
                customer = await session.get(User, order.user_id)
                refunds.append(
                    (customer.telegram_id, order.id, order.product, amount)
                )

        rejected_count = len(orders)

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

    for telegram_id, order_id, product, amount in refunds:
        await notify_order_status_changed(
            telegram_id, order_id, product, "cancelled", refunded_uzs=amount
        )


# ==========================================
# BOTNI ISHGA TUSHIRISH
# ==========================================



# ==========================================
# MIJOZLAR UCHUN YORDAM VA BUYURTMALAR
# ==========================================

SUPPORT_WAITING = set()


@dp.callback_query(lambda c: c.data == "user:support")
async def support_start(callback: CallbackQuery):
    if not callback.message:
        await callback.answer()
        return

    if await is_user_blocked(callback.from_user.id):
        await callback.answer("Hisobingiz bloklangan.", show_alert=True)
        return

    SUPPORT_WAITING.add(callback.from_user.id)

    support_username = ""
    async with SessionLocal() as session:
        result = await session.execute(
            select(AdminSetting).where(
                AdminSetting.key == "support_username"
            )
        )
        setting = result.scalar_one_or_none()
        if setting and setting.value:
            candidate = setting.value.strip().lstrip("@")
            if re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{4,31}", candidate):
                support_username = candidate

    support_line = (
        f"\n\nQo‘shimcha aloqa: @{html.escape(support_username)}"
        if support_username else ""
    )

    await callback.answer()
    await callback.message.answer(
        "🎧 <b>Yordam markazi</b>\n\n"
        "Savolingiz yoki muammoingizni shu yerga yozing. "
        "Xabaringiz administratorlarga yuboriladi."
        f"{support_line}\n\n"
        "Bekor qilish uchun /cancel buyrug‘ini yuboring.",
        parse_mode="HTML",
    )


@dp.message(Command("cancel"))
async def support_cancel(message: Message):
    if message.from_user:
        SUPPORT_WAITING.discard(message.from_user.id)
    await message.answer("Yordam murojaati bekor qilindi.")


@dp.message(Command("orders"))
async def orders_command(message: Message):
    if not message.from_user:
        return
    if await reject_if_blocked(message):
        return
    await show_user_orders(message, message.from_user.id)


@dp.callback_query(lambda c: c.data == "user:orders")
async def orders_callback(callback: CallbackQuery):
    if await is_user_blocked(callback.from_user.id):
        await callback.answer("Hisobingiz bloklangan.", show_alert=True)
        return
    await callback.answer()
    if callback.message:
        await show_user_orders(callback.message, callback.from_user.id)


async def show_user_orders(message: Message, telegram_id: int | None = None):
    if telegram_id is None:
        if not message.from_user:
            return
        telegram_id = message.from_user.id

    async with SessionLocal() as session:
        result = await session.execute(
            select(User).where(
                User.telegram_id == telegram_id
            )
        )
        user = result.scalar_one_or_none()

        if user is None:
            await message.answer("Hozircha buyurtmalaringiz mavjud emas.")
            return

        result = await session.execute(
            select(Order)
            .where(Order.user_id == user.id)
            .order_by(Order.created_at.desc())
            .limit(10)
        )
        orders = result.scalars().all()

    if not orders:
        await message.answer(
            "📦 <b>Buyurtmalarim</b>\n\n"
            "Hozircha buyurtmalaringiz mavjud emas.",
            parse_mode="HTML",
            reply_markup=market_keyboard(),
        )
        return

    labels = {
        "pending": "⏳ Kutilmoqda",
        "pending_payment": "💳 To‘lov kutilmoqda",
        "completed": "✅ Bajarildi",
        "cancelled": "❌ Bekor qilindi",
    }

    lines = ["📦 <b>SO‘NGGI BUYURTMALARIM</b>\n"]
    for order in orders:
        lines.append(
            f"🆔 <b>#{order.id}</b>\n"
            f"📦 Xizmat: {html.escape(str(order.product))}\n"
            f"👤 Nishon: {html.escape(str(order.target))}\n"
            f"🔢 Miqdor: {order.quantity}\n"
            f"💰 Summa: {order.amount_uzs:,} so‘m\n"
            f"📍 Holat: {labels.get(order.status, order.status)}\n"
        )

    await message.answer(
        "\n".join(lines),
        parse_mode="HTML",
        reply_markup=market_keyboard(),
    )


@dp.message(
    lambda m: (
        m.chat.type == "private"
        and m.from_user is not None
        and m.from_user.id in SUPPORT_WAITING
    )
)
async def receive_support_message(message: Message):
    user_id = message.from_user.id

    if message.text and message.text.startswith("/"):
        return

    SUPPORT_WAITING.discard(user_id)

    if await reject_if_blocked(message):
        return

    sent = 0
    for admin_id in settings.admins:
        try:
            header = await bot.send_message(
                admin_id,
                "🎧 <b>YANGI MIJOZ MUROJAATI</b>\n\n"
                f"👤 Ism: {html.escape(message.from_user.full_name)}\n"
                f"🆔 Mijoz ID: <code>{user_id}</code>\n"
                f"📱 Username: @{html.escape(message.from_user.username or 'yo‘q')}\n\n"
                "Javob berish uchun ushbu xabarga Reply qiling.",
                parse_mode="HTML",
            )
            await remember_support_message(admin_id, header.message_id, user_id)
            copied = await bot.copy_message(
                chat_id=admin_id,
                from_chat_id=message.chat.id,
                message_id=message.message_id,
            )
            await remember_support_message(admin_id, copied.message_id, user_id)
            sent += 1
        except Exception:
            logging.exception("Mijoz murojaatini adminga yuborib bo‘lmadi.")

    if sent:
        await message.answer(
            "✅ Murojaatingiz administratorga yuborildi. "
            "Javob kelganda shu bot orqali olasiz."
        )
    else:
        await message.answer(
            "⚠️ Hozir murojaatni yuborib bo‘lmadi. "
            "Birozdan keyin qayta urinib ko‘ring."
        )


# Kimga javob berish matndan o'qilmaydi: ism yoki xabar ichiga boshqa
# odamning ID'sini yozib, javobni o'sha tomonga burib yuborish mumkin edi.
async def support_reply_target(message: Message):
    if not (
        message.chat.type == "private"
        and message.from_user is not None
        and message.from_user.id in settings.admins
        and message.reply_to_message is not None
    ):
        return False

    async with SessionLocal() as session:
        customer_id = (await session.execute(
            select(SupportMessage.customer_id).where(
                SupportMessage.admin_chat_id == message.chat.id,
                SupportMessage.message_id == message.reply_to_message.message_id,
            )
        )).scalar_one_or_none()

    if customer_id is not None:
        return {"customer_id": customer_id}

    if "🆔 Mijoz ID: " in (message.reply_to_message.text or ""):
        return {"customer_id": None}

    return False


@dp.message(support_reply_target)
async def admin_support_reply(message: Message, customer_id: int | None):
    if customer_id is None:
        await message.reply(
            "❌ Javob yuborilmadi: bu xabar kimdan kelganini aniqlab "
            "bo‘lmadi (eski xabar). Mijoz «Yordam» tugmasi orqali qayta yozsin."
        )
        return

    try:
        await bot.copy_message(
            chat_id=customer_id,
            from_chat_id=message.chat.id,
            message_id=message.message_id,
        )
        await message.reply("✅ Javob mijozga yuborildi.")
    except Exception:
        logging.exception("Admin javobini mijozga yuborishda xato.")
        await message.reply(
            "❌ Javob yuborilmadi. Mijoz botni bloklagan bo‘lishi mumkin."
        )


async def remember_support_message(
    admin_chat_id: int,
    message_id: int,
    customer_id: int,
):
    try:
        async with SessionLocal() as session:
            session.add(SupportMessage(
                admin_chat_id=admin_chat_id,
                message_id=message_id,
                customer_id=customer_id,
            ))
            await session.commit()
    except Exception:
        logging.exception("Yordam xabarini eslab qolib bo‘lmadi.")


async def main():
    await init_db()
    await setup_commands()
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
