import asyncio
import logging
from aiogram import Bot, Dispatcher
from aiogram.filters import Command
from aiogram.types import Message, InlineKeyboardMarkup, InlineKeyboardButton, WebAppInfo
from sqlalchemy import select, func
from .config import get_settings
from .database import SessionLocal, init_db
from .models import User, Order

logging.basicConfig(level=logging.INFO)
settings = get_settings()
bot = Bot(token=settings.bot_token)
dp = Dispatcher()


@dp.message(Command("start"))
async def start(message: Message):
    # web_app tugmasini Telegram faqat shaxsiy chatda qabul qiladi.
    if message.chat.type != "private":
        await message.answer("Do‘konni ochish uchun botga shaxsiy chatda /start yozing.")
        return
    keyboard = InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="⭐ Do‘konni ochish", web_app=WebAppInfo(url=settings.webapp_url))
    ]])
    await message.answer(
        f"Salom, {message.from_user.first_name}!\n\n"
        "NEXAR Stars Market'ga xush kelibsiz. Do‘konni ochish uchun quyidagi tugmani bosing.\n\n"
        "Buyruqlar: /balance, /help",
        reply_markup=keyboard,
    )


@dp.message(Command("help"))
async def help_command(message: Message):
    await message.answer(
        "NEXAR Stars Market yordam bo‘limi\n\n"
        "/start — do‘konni ochish\n"
        "/balance — balansni ko‘rish\n"
        "/help — yordam\n"
        "/admin — administrator statistikasi"
    )


@dp.message(Command("balance"))
async def balance(message: Message):
    async with SessionLocal() as session:
        result = await session.execute(select(User).where(User.telegram_id == message.from_user.id))
        user = result.scalar_one_or_none()
        amount = user.balance_uzs if user else 0
    await message.answer(f"💳 Balansingiz: {amount:,} so‘m".replace(",", " "))


@dp.message(Command("admin"))
async def admin(message: Message):
    if message.from_user.id not in settings.admins:
        await message.answer("⛔ Bu buyruq faqat administratorlar uchun.")
        return
    async with SessionLocal() as session:
        users_count = (await session.execute(select(func.count(User.id)))).scalar_one()
        orders_count = (await session.execute(select(func.count(Order.id)))).scalar_one()
        pending_count = (await session.execute(
            select(func.count(Order.id)).where(Order.status.in_(["pending", "pending_payment"]))
        )).scalar_one()
    await message.answer(
        "🛠 NEXAR ADMIN\n\n"
        f"Foydalanuvchilar: {users_count}\n"
        f"Buyurtmalar: {orders_count}\n"
        f"Kutilayotgan: {pending_count}"
    )


async def main():
    await init_db()
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
