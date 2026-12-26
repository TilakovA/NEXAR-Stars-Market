import hashlib
import hmac
import json
import time
from urllib.parse import parse_qsl
from .config import get_settings


class TelegramAuthError(ValueError):
    pass


def validate_telegram_init_data(init_data: str) -> dict:
    """Validate Telegram Mini App initData using Telegram's documented HMAC scheme."""
    settings = get_settings()
    if not init_data:
        raise TelegramAuthError("Telegram initData yo‘q.")

    values = dict(parse_qsl(init_data, keep_blank_values=True))
    received_hash = values.pop("hash", None)
    if not received_hash:
        raise TelegramAuthError("initData hash topilmadi.")

    auth_date_raw = values.get("auth_date")
    try:
        auth_date = int(auth_date_raw or "0")
    except ValueError as exc:
        raise TelegramAuthError("auth_date noto‘g‘ri.") from exc

    now = int(time.time())
    if auth_date <= 0 or now - auth_date > settings.telegram_auth_max_age or auth_date > now + 60:
        raise TelegramAuthError("Telegram sessiyasi eskirgan. Mini App'ni qayta oching.")

    data_check_string = "\n".join(f"{key}={value}" for key, value in sorted(values.items()))
    secret_key = hmac.new(
        b"WebAppData",
        settings.bot_token.encode("utf-8"),
        hashlib.sha256,
    ).digest()
    calculated = hmac.new(
        secret_key,
        data_check_string.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()

    # bytes bilan solishtiramiz: ASCII bo'lmagan hash str holida TypeError beradi.
    if not hmac.compare_digest(calculated.encode(), received_hash.encode()):
        raise TelegramAuthError("Telegram imzosi tasdiqlanmadi.")

    try:
        user = json.loads(values.get("user", "{}"))
    except json.JSONDecodeError as exc:
        raise TelegramAuthError("Telegram user ma’lumoti noto‘g‘ri.") from exc

    if not isinstance(user, dict) or not user.get("id"):
        raise TelegramAuthError("Telegram foydalanuvchisi aniqlanmadi.")
    return user
