"""Gift kataklaridagi Telegramning haqiqiy sovg'a animatsiyalari.

Rasm fayllari loyihaga qo'shilmaydi: bot ularni getAvailableGifts orqali
o'qib uzatadi. Admin "Hammaga ko'rsatish"ni bosmaguncha faqat adminlarga
ko'rinadi. Gift xaridi va yuborilishiga (gifts.py) aloqasi yo'q.
"""

import asyncio
import logging
import time

from fastapi import APIRouter, Depends, HTTPException, Path
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from .admin_api import require_admin, write_audit
from .bot import bot
from .config import get_settings
from .database import get_db
from .models import AdminSetting
from .premium_emoji import kind, sticker_response, viewer
from .rate_limit import RateLimiter

logger = logging.getLogger(__name__)
router = APIRouter()

SETTING_KEY = "gift_stickers"
CACHE_TTL = 600

info_limit = RateLimiter(60, 60)
file_limit = RateLimiter(200, 60)

_cache: dict = {"at": 0.0, "items": {}}
_lock = asyncio.Lock()


async def load_gifts() -> dict:
    """gift ID -> sticker. Ro'yxat 10 daqiqa xotirada turadi."""
    async with _lock:
        if _cache["items"] and time.monotonic() - _cache["at"] < CACHE_TTL:
            return _cache["items"]

        try:
            available = await bot.get_available_gifts()
        except Exception as exc:
            # Xato matnida bot tokeni bo'lishi mumkin, faqat turi yoziladi.
            logger.warning("Giftlar ro'yxati olinmadi: %s", type(exc).__name__)
            if _cache["items"]:
                return _cache["items"]
            raise HTTPException(
                status_code=502,
                detail="Giftlarni Telegramdan olib bo‘lmadi.",
            ) from None

        _cache["items"] = {gift.id: gift.sticker for gift in available.gifts}
        _cache["at"] = time.monotonic()
        return _cache["items"]


async def _setting(db: AsyncSession) -> AdminSetting | None:
    return (await db.execute(
        select(AdminSetting).where(AdminSetting.key == SETTING_KEY)
    )).scalar_one_or_none()


async def is_published(db: AsyncSession) -> bool:
    row = await _setting(db)
    return row is not None and row.value == "true"


@router.get("/api/gift-stickers")
async def gift_stickers(
    user_id: int = Depends(viewer),
    db: AsyncSession = Depends(get_db),
):
    info_limit.check(user_id)
    admin = user_id in get_settings().admins
    published = await is_published(db)
    items = {}

    if admin or published:
        items = {
            gift_id: kind(sticker)
            for gift_id, sticker in (await load_gifts()).items()
        }

    return {"admin": admin, "published": published, "items": items}


@router.get("/api/gift-stickers/file/{gift_id}")
async def gift_sticker_file(
    gift_id: str = Path(pattern=r"^[0-9]{1,32}$"),
    user_id: int = Depends(viewer),
    db: AsyncSession = Depends(get_db),
):
    file_limit.check(user_id)

    if user_id not in get_settings().admins and not await is_published(db):
        raise HTTPException(status_code=404, detail="Gift topilmadi.")

    sticker = (await load_gifts()).get(gift_id)
    if sticker is None:
        raise HTTPException(status_code=404, detail="Gift topilmadi.")

    return await sticker_response(sticker)


class Visibility(BaseModel):
    published: bool


@router.put("/api/admin/gift-stickers")
async def set_gift_stickers(
    payload: Visibility,
    admin_id: int = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    value = "true" if payload.published else "false"
    row = await _setting(db)

    if row is None:
        db.add(AdminSetting(key=SETTING_KEY, value=value))
    else:
        row.value = value

    await write_audit(db, admin_id, "gift_stickers_updated", "catalog", value)
    await db.commit()

    return {"success": True, "published": payload.published}
