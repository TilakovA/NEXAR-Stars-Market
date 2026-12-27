import asyncio
import logging

from aiogram import Bot, Dispatcher
from aiogram.filters import Command
from aiogram.types import (
    Message,
    InlineKeyboardMarkup,
    InlineKeyboardButton,
    WebAppInfo,
    BotCommand,
    BotCommandScopeAllPrivateChats,
)
from sqlalchemy import select, func

from .config import get_settings
from .database import SessionLocal, init_db
from .models import User, Order


logging.basicConfig(level=logging.INFO)

settings = get_settings()

bot = Bot(token=settings.bot_token)
dp = Dispatcher()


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
    ]

    await bot.set_my_commands(
        commands=commands,
        scope=BotCommandScopeAllPrivateChats(),
        language_code="",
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

    first_name = (
        message.from_user.first_name
        if message.from_user
        else "foydalanuvchi"
    )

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


# ==========================================
# /HELP
# ==========================================

@dp.message(Command("help"))
async def help_command(message: Message):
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
        "/help — Yordam olish\n\n"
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
# /BALANCE
# ==========================================

@dp.message(Command("balance"))
async def balance(message: Message):
    if not message.from_user:
        return

    async with SessionLocal() as session:
        result = await session.execute(
            select(User).where(
                User.telegram_id == message.from_user.id
            )
        )

        user = result.scalar_one_or_none()

        amount = user.balance_uzs if user else 0

    formatted_amount = f"{amount:,}".replace(",", " ")

    await message.answer(
        f"💳 Balansingiz: {formatted_amount} so‘m"
    )


# ==========================================
# /ADMIN
# ==========================================

@dp.message(Command("admin"))
async def admin(message: Message):
    if not message.from_user:
        return

    if message.from_user.id not in settings.admins:
        await message.answer(
            "⛔ Bu buyruq faqat administratorlar uchun."
        )
        return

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

    await message.answer(
        "🛠 NEXAR ADMIN\n\n"
        f"👤 Foydalanuvchilar: {users_count}\n"
        f"📦 Buyurtmalar: {orders_count}\n"
        f"⏳ Kutilayotgan: {pending_count}"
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
