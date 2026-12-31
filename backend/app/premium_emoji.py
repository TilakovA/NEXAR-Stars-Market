"""Premium kartalaridagi emoji: Telegramdagi emoji paketidan olinadi.

Rasm fayllari loyihaga qo'shilmaydi: bot ularni rasmiy Bot API orqali
o'qib, mini appga uzatadi (bot tokeni serverdan chiqmaydi). Admin
"Hammaga ko'rsatish"ni bosmaguncha emoji faqat adminlarga ko'rinadi.
Buyurtma va to'lov mexanizmiga aloqasi yo'q.
"""

import asyncio
import json
import logging
import time
import zlib
from collections import OrderedDict

from fastapi import APIRouter, Depends, Header, HTTPException, Path
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from .admin_api import require_admin, write_audit
from .bot import bot
from .config import get_settings
from .database import get_db
from .models import AdminSetting
from .rate_limit import RateLimiter
from .security import TelegramAuthError, validate_telegram_init_data

logger = logging.getLogger(__name__)
router = APIRouter()

SETTING_KEY = "premium_emoji"
PACK_TTL = 600
MAX_FILE_BYTES = 1_000_000
MAX_LOTTIE_BYTES = 4_000_000
MAX_CACHED_FILES = 250

MEDIA_TYPES = {
    "lottie": "application/json",
    "video": "video/webm",
    "image": "image/webp",
}

info_limit = RateLimiter(60, 60)
# Admin tanlayotganda paketdagi hamma emoji birdan yuklanadi.
file_limit = RateLimiter(400, 60)

_pack: dict = {"at": 0.0, "items": {}}
_pack_lock = asyncio.Lock()
_files: OrderedDict[str, bytes] = OrderedDict()


def viewer(authorization: str | None = Header(default=None)) -> int:
    """Faqat imzo tekshiriladi: fayl so'rovlari bazaga yozmasligi kerak."""
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Avtorizatsiya talab qilinadi.")
    try:
        user = validate_telegram_init_data(
            authorization.removeprefix("Bearer ").strip()
        )
    except TelegramAuthError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc
    return int(user["id"])


def kind(sticker) -> str:
    if sticker.is_animated:
        return "lottie"
    return "video" if sticker.is_video else "image"


async def load_pack() -> dict:
    """custom_emoji_id -> sticker. Paket 10 daqiqa xotirada turadi."""
    async with _pack_lock:
        if _pack["items"] and time.monotonic() - _pack["at"] < PACK_TTL:
            return _pack["items"]

        try:
            sticker_set = await bot.get_sticker_set(
                name=get_settings().premium_emoji_set
            )
        except Exception as exc:
            # Xato matnida bot tokeni bo'lishi mumkin, faqat turi yoziladi.
            logger.warning("Emoji paketi olinmadi: %s", type(exc).__name__)
            if _pack["items"]:
                return _pack["items"]
            raise HTTPException(
                status_code=502,
                detail="Emoji paketini Telegramdan olib bo‘lmadi.",
            ) from None

        _pack["items"] = {
            sticker.custom_emoji_id: sticker
            for sticker in sticker_set.stickers
            if sticker.custom_emoji_id
        }
        _pack["at"] = time.monotonic()
        return _pack["items"]


def file_error() -> HTTPException:
    return HTTPException(status_code=502, detail="Emoji faylini olib bo‘lmadi.")


async def load_file(sticker) -> bytes:
    key = sticker.file_unique_id
    if key in _files:
        _files.move_to_end(key)
        return _files[key]

    if (sticker.file_size or 0) > MAX_FILE_BYTES:
        raise file_error()

    try:
        buffer = await bot.download(sticker.file_id)
        body = buffer.read()
    except Exception as exc:
        logger.warning("Emoji fayli olinmadi: %s", type(exc).__name__)
        raise file_error() from None

    if not body or len(body) > MAX_FILE_BYTES:
        raise file_error()

    _files[key] = body
    while len(_files) > MAX_CACHED_FILES:
        _files.popitem(last=False)
    return body


def unpack_tgs(data: bytes) -> bytes:
    """TGS = gzip qilingan Lottie JSON."""
    stream = zlib.decompressobj(16 + zlib.MAX_WBITS)
    try:
        body = stream.decompress(data, MAX_LOTTIE_BYTES)
    except zlib.error:
        raise file_error() from None
    if not stream.eof:
        raise file_error()
    return body


async def read_choice(db: AsyncSession) -> tuple[str, bool]:
    row = (await db.execute(
        select(AdminSetting).where(AdminSetting.key == SETTING_KEY)
    )).scalar_one_or_none()

    if row is None:
        return "", False
    try:
        data = json.loads(row.value)
        return str(data.get("id") or ""), data.get("published") is True
    except (ValueError, TypeError, AttributeError):
        return "", False


@router.get("/api/premium-emoji")
async def premium_emoji(
    user_id: int = Depends(viewer),
    db: AsyncSession = Depends(get_db),
):
    info_limit.check(user_id)
    admin = user_id in get_settings().admins
    emoji_id, published = await read_choice(db)
    result = {"admin": admin, "published": published, "selected": None}

    if not admin and not (published and emoji_id):
        return result

    items = await load_pack()
    if emoji_id in items:
        result["selected"] = {"id": emoji_id, "format": kind(items[emoji_id])}
    if admin:
        result["items"] = [
            {"id": key, "format": kind(sticker)}
            for key, sticker in items.items()
        ]
    return result


@router.get("/api/premium-emoji/file/{emoji_id}")
async def premium_emoji_file(
    emoji_id: str = Path(pattern=r"^[0-9]{1,32}$"),
    user_id: int = Depends(viewer),
    db: AsyncSession = Depends(get_db),
):
    file_limit.check(user_id)

    # Oddiy foydalanuvchi faqat e'lon qilingan emojini oladi.
    if user_id not in get_settings().admins:
        selected, published = await read_choice(db)
        if not published or emoji_id != selected:
            raise HTTPException(status_code=404, detail="Emoji topilmadi.")

    sticker = (await load_pack()).get(emoji_id)
    if sticker is None:
        raise HTTPException(status_code=404, detail="Emoji topilmadi.")

    return await sticker_response(sticker)


async def sticker_response(sticker) -> Response:
    fmt = kind(sticker)
    body = await load_file(sticker)
    if fmt == "lottie":
        body = unpack_tgs(body)

    return Response(
        content=body,
        media_type=MEDIA_TYPES[fmt],
        headers={
            "Cache-Control": "private, max-age=86400",
            "X-Content-Type-Options": "nosniff",
        },
    )


class EmojiChoice(BaseModel):
    emoji_id: str = Field(pattern=r"^[0-9]{1,32}$")
    published: bool


@router.put("/api/admin/premium-emoji")
async def set_premium_emoji(
    payload: EmojiChoice,
    admin_id: int = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    if payload.emoji_id not in await load_pack():
        raise HTTPException(status_code=400, detail="Bu emoji paketda yo‘q.")

    value = json.dumps({"id": payload.emoji_id, "published": payload.published})
    row = (await db.execute(
        select(AdminSetting).where(AdminSetting.key == SETTING_KEY)
    )).scalar_one_or_none()

    if row is None:
        db.add(AdminSetting(key=SETTING_KEY, value=value))
    else:
        row.value = value

    await write_audit(db, admin_id, "premium_emoji_updated", "catalog", value)
    await db.commit()

    return {"success": True, "published": payload.published}
