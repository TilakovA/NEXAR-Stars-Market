"""Username bo'yicha ochiq Telegram profilini (ism va rasm) olish.

Bot API boshqa foydalanuvchini username orqali qaytarmaydi, shuning uchun
https://t.me/<username> ochiq sahifasidagi Open Graph meta teglari o'qiladi.
"""

import asyncio
import html
import logging
import re

import aiohttp

USERNAME_RE = re.compile(r"[A-Za-z][A-Za-z0-9_]{4,31}")

logger = logging.getLogger(__name__)


def _meta(page: str, name: str) -> str:
    match = re.search(rf'<meta\s+property="og:{name}"\s+content="([^"]*)"', page)
    return html.unescape(match.group(1)).strip() if match else ""


def parse_profile(page: str, username: str) -> dict | None:
    title = _meta(page, "title")
    # Mavjud bo'lmagan username sahifasining sarlavhasi "Telegram: Contact @..." bo'ladi.
    if not title or title.startswith("Telegram: "):
        return None

    photo_url = _meta(page, "image")
    # Rasmi yo'q profillarda Telegram logotipi keladi.
    if not photo_url.startswith("https://") or "/img/t_logo" in photo_url:
        photo_url = ""

    return {"username": username, "name": title, "photo_url": photo_url}


async def fetch_profile(username: str) -> dict | None:
    """username oldindan USERNAME_RE bilan tekshirilgan bo'lishi shart."""
    try:
        timeout = aiohttp.ClientTimeout(total=8)
        async with aiohttp.ClientSession(timeout=timeout) as session:
            async with session.get(f"https://t.me/{username}", allow_redirects=False) as response:
                if response.status != 200:
                    logger.warning("t.me javobi: %s", response.status)
                    return None
                page = await response.text(errors="replace")
    except (aiohttp.ClientError, asyncio.TimeoutError) as exc:
        logger.warning("t.me bilan bog'lanib bo'lmadi: %s", exc)
        return None

    return parse_profile(page, username)
