
import asyncio
import logging
import html
import re

from aiogram import BaseMiddleware, Bot, Dispatcher
from aiogram.filters import Command
from aiogram.filters.command import CommandObject
from aiogram.types import (
    Message,
    CallbackQuery,
    InlineKeyboardMarkup,
    InlineKeyboardButton,
    WebAppInfo,
    BotCommand,
    BotCommandScopeAllPrivateChats,
    PreCheckoutQuery,
)

from sqlalchemy import select, func, update

from .config import get_settings
from .database import SessionLocal, init_db
from .models import User, Order, UserAdminState, AdminSetting

from .gift_automation import (
    claim_recipient,
    send_gift_invoice,
    confirm_gift_payment,
    deliver_paid_gift,
)


logging.basicConfig(level=logging.INFO)

settings = get_settings()

bot = Bot(token=settings.bot_token)
dp = Dispatcher()


class MaintenanceMiddleware(BaseMiddleware):
    async def __call__(self, handler, event, data):
        # To'lov tasdig'i maintenance rejimida ham albatta qayta ishlanishi kerak.
        if getattr(event, "successful_payment", None):
            return await handler(event, data)

        # Avval boshlangan Gift buyurtmalarini yakunlashga ruxsat beramiz.
        event_text = (getattr(event, "text", "") or "").strip()
        if event_text.startswith("/start giftclaim_") or event_text.startswith("/giftpay"):
            return await handler(event, data)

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
        "🌟 <b>YANGI 1 OYLIK PREMIUM BUYURTMASI</b>\n\n"
        f"🆔 Buyurtma: #{order.id}\n"
        f"🆔 Telegram ID: <code>{customer_telegram_id}</code>\n"
        f"📱 Username: @{html.escape(username or 'yo‘q')}\n"
        f"🎯 Qabul qiluvchi: {html.escape(customer_name or 'Telegram user')}\n"
        f"💰 Summa: {order.amount_uzs:,} so‘m\n"
        "📦 Tarif: 1 oy\n"
        "📍 Holat: ⏳ Admin tomonidan bajarilishi kerak.\n\n"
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
                "1 oylik Premium buyurtmasini adminga yuborib bo‘lmadi."
            )


async def notify_order_status_changed(
    telegram_id: int,
    order_id: int,
    product: str,
    status: str,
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
async def start(message: Message, command: CommandObject):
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

    # Gift oluvchini kanal obunasidan oldin tasdiqlaymiz.
    start_arg = (command.args or "").strip()
    if start_arg.startswith("giftclaim_"):
        token = start_arg[len("giftclaim_"):]

        async with SessionLocal() as session:
            order_id = await claim_recipient(
                session,
                token,
                message.from_user.id,
                message.from_user.username,
            )

        if order_id is None:
            await message.answer(
                "❌ Bu sovg‘a havolasi yaroqsiz, muddati tugagan "
                "yoki avval ishlatilgan."
            )
            return

        await message.answer(
            "🎁 <b>Sovg‘a oluvchi tasdiqlandi!</b>\n\n"
            "Endi xaridorga Telegram Stars orqali to‘lov invoice'i yuboriladi. "
            "To‘lov tasdiqlangach sovg‘a avtomatik yetkaziladi.",
            parse_mode="HTML",
        )

        try:
            async with SessionLocal() as session:
                sent = await send_gift_invoice(
                    message.bot,
                    session,
                    order_id,
                )

            if not sent:
                await message.answer(
                    "⚠️ Buyurtma topilmadi yoki invoice yuborish uchun "
                    "ma’lumotlar tayyor emas. Market yordam xizmatiga murojaat qiling."
                )
        except Exception:
            logging.exception("Gift invoice yuborishda xato: order=%s", order_id)
            await message.answer(
                "⚠️ Xaridorga invoice yuborishda vaqtinchalik xato yuz berdi. "
                "Yordam xizmatiga murojaat qiling."
            )
        return

    if not await is_subscribed(message.bot, message.from_user.id):
        await send_subscription_required(message)
        return

    await send_market_welcome(message)


# ==========================================

# ==========================================
# GIFT INVOICE — XAVFSIZ QAYTA YUBORISH
# ==========================================

@dp.message(Command("giftpay"))
async def giftpay_command(message: Message, command: CommandObject):
    """Invoice'ni faqat buyurtma egasiga qayta yuboradi."""
    if not message.from_user or message.chat.type != "private":
        return

    raw_order_id = (command.args or "").strip()

    if not raw_order_id.isdigit():
        await message.answer("Buyurtma raqamini kiriting: /giftpay 123")
        return

    order_id = int(raw_order_id)

    try:
        async with SessionLocal() as session:
            result = await session.execute(
                select(Order, User)
                .join(User, User.id == Order.user_id)
                .where(
                    Order.id == order_id,
                    User.telegram_id == message.from_user.id,
                )
            )
            row = result.first()

            if row is None:
                await message.answer(
                    "❌ Bunday buyurtma topilmadi yoki u Sizga tegishli emas."
                )
                return

            order, buyer = row

            if (
                order.product != "gift"
                or order.status != "pending_payment"
                or not order.recipient_telegram_id
            ):
                await message.answer(
                    "⚠️ Bu buyurtma uchun invoice yuborish hozir mumkin emas."
                )
                return

            sent = await send_gift_invoice(
                message.bot,
                session,
                order_id,
            )

        if sent:
            await message.answer(
                f"✅ Buyurtma #{order_id} uchun to‘lov invoice'i yuborildi."
            )
        else:
            await message.answer(
                "⚠️ Invoice yuborilmadi. Buyurtma holatini tekshiring."
            )

    except Exception:
        logging.exception(
            "Gift invoice qayta yuborishda xato: order=%s",
            order_id,
        )
        await message.answer(
            "⚠️ Invoice yuborishda xatolik yuz berdi. Keyinroq urinib ko‘ring."
        )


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
# TELEGRAM STARS — GIFT PAYMENTS
# ==========================================

@dp.pre_checkout_query()
async def gift_pre_checkout(query: PreCheckoutQuery):
    """Telegram checkout bosqichida buyurtma va summani tekshiradi."""
    try:
        async with SessionLocal() as session:
            result = await session.execute(
                select(Order, User)
                .join(User, User.id == Order.user_id)
                .where(
                    Order.payment_payload == query.invoice_payload,
                    User.telegram_id == query.from_user.id,
                )
            )
            row = result.first()

            valid = False
            if row:
                order, buyer = row
                valid = bool(
                    order.product == "gift"
                    and order.status == "pending_payment"
                    and order.delivery_status == "not_applicable"
                    and order.amount_stars == query.total_amount
                    and query.currency == "XTR"
                    and order.recipient_telegram_id
                    and order.gift_telegram_id
                )

        if valid:
            await query.answer(ok=True)
        else:
            await query.answer(
                ok=False,
                error_message="Buyurtma yoki to‘lov ma’lumotlari yaroqsiz. "
                              "Marketdan yangi buyurtma yarating.",
            )
    except Exception:
        logging.exception("Gift pre-checkout tekshiruvida xato.")
        await query.answer(
            ok=False,
            error_message="To‘lovni tekshirishda xatolik. Keyinroq urinib ko‘ring.",
        )


@dp.message(lambda message: bool(message.successful_payment))
async def gift_successful_payment(message: Message):
    """Faqat Telegram tasdiqlagan to‘lovdan keyin sovg‘ani yetkazadi."""
    if not message.from_user or not message.successful_payment:
        return

    payment = message.successful_payment

    try:
        async with SessionLocal() as session:
            order_id = await confirm_gift_payment(
                session,
                buyer_telegram_id=message.from_user.id,
                payload=payment.invoice_payload,
                currency=payment.currency,
                total_amount=payment.total_amount,
                charge_id=payment.telegram_payment_charge_id,
            )

        if order_id is None:
            await message.answer(
                "⚠️ To‘lov xabari olindi, lekin buyurtmani avtomatik "
                "tasdiqlash amalga oshmadi. Iltimos, yordam xizmatiga murojaat qiling."
            )
            return

        async with SessionLocal() as session:
            delivered = await deliver_paid_gift(
                message.bot,
                session,
                order_id,
            )

        async with SessionLocal() as session:
            result = await session.execute(
                select(Order).where(Order.id == order_id)
            )
            order = result.scalar_one_or_none()
            recipient_id = order.recipient_telegram_id if order else None
            final_status = order.status if order else None
            final_delivery_status = (
                order.delivery_status if order else None
            )

        if delivered or final_delivery_status == "delivered":
            await message.answer(
                f"🎉 <b>To‘lov muvaffaqiyatli!</b>\n\n"
                f"🎁 Buyurtma #{order_id} sovg‘asi oluvchiga yuborilgan.\n"
                "Xaridingiz uchun rahmat!",
                parse_mode="HTML",
            )
        elif final_delivery_status == "failed":
            await message.answer(
                f"✅ To‘lov qabul qilindi. Buyurtma #{order_id}.\n\n"
                "⚠️ Telegram sovg‘ani yuborishni rad etdi. "
                "Buyurtma avtomatik qayta yuborilmaydi; "
                "yordam xizmati holatni tekshiradi."
            )
        else:
            await message.answer(
                f"✅ To‘lov qabul qilindi. Buyurtma #{order_id}.\n\n"
                "⚠️ Sovg‘ani yetkazish holati hali tasdiqlanmadi. "
                "Xavfsizlik uchun sovg‘a avtomatik qayta yuborilmaydi; "
                "yordam xizmati holatni tekshiradi."
            )

        if delivered and recipient_id:
            try:
                await message.bot.send_message(
                    recipient_id,
                    "🎁 Sizga NEXAR Stars Market orqali Telegram sovg‘asi yuborildi! "
                    "Telegram sovg‘alar bo‘limini tekshiring.",
                )
            except Exception:
                logging.exception(
                    "Gift oluvchiga xabar yuborilmadi: order=%s",
                    order_id,
                )

    except Exception:
        logging.exception("Gift successful_payment ishlovida xato.")
        await message.answer(
            "⚠️ To‘lov xabari olindi, ammo avtomatik ishlovda xatolik yuz berdi. "
            "Buyurtmangizni tekshirish uchun yordam xizmatiga murojaat qiling."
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
            await bot.send_message(
                admin_id,
                "🎧 <b>YANGI MIJOZ MUROJAATI</b>\n\n"
                f"👤 Ism: {html.escape(message.from_user.full_name)}\n"
                f"🆔 Mijoz ID: <code>{user_id}</code>\n"
                f"📱 Username: @{html.escape(message.from_user.username or 'yo‘q')}\n\n"
                "Javob berish uchun ushbu xabarga Reply qiling.",
                parse_mode="HTML",
            )
            await bot.copy_message(
                chat_id=admin_id,
                from_chat_id=message.chat.id,
                message_id=message.message_id,
            )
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


@dp.message(
    lambda m: (
        m.chat.type == "private"
        and m.from_user is not None
        and m.from_user.id in settings.admins
        and m.reply_to_message is not None
        and m.reply_to_message.text is not None
        and "🆔 Mijoz ID: " in m.reply_to_message.text
    )
)
async def admin_support_reply(message: Message):
    header = message.reply_to_message.text
    try:
        marker = "🆔 Mijoz ID: "
        customer_id = int(
            header.split(marker, 1)[1].splitlines()[0].strip()
        )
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


async def main():
    await init_db()
    await setup_commands()
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
