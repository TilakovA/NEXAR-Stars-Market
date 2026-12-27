import hashlib
import hmac
import json
import re
import time
from urllib.parse import parse_qsl

from .config import get_settings


class TelegramAuthError(ValueError):
    pass


MAX_INIT_DATA_LENGTH = 16384
MAX_INIT_DATA_FIELDS = 64
HASH_PATTERN = re.compile(r"^[0-9a-f]{64}$")
AUTH_DATE_PATTERN = re.compile(r"^[0-9]{1,12}$")


def validate_telegram_init_data(init_data: str) -> dict:
    """Telegram Mini App initData imzosini qat'iy tekshiradi."""

    settings = get_settings()

    if not isinstance(init_data, str) or not init_data:
        raise TelegramAuthError("Telegram initData yo‘q.")

    if len(init_data) > MAX_INIT_DATA_LENGTH:
        raise TelegramAuthError("Telegram initData hajmi juda katta.")

    try:
        pairs = parse_qsl(
            init_data,
            keep_blank_values=True,
            strict_parsing=True,
            max_num_fields=MAX_INIT_DATA_FIELDS,
            encoding="utf-8",
            errors="strict",
        )
    except (ValueError, UnicodeDecodeError) as exc:
        raise TelegramAuthError("Telegram initData formati noto‘g‘ri.") from exc

    # Takrorlangan parametrlarni rad etamiz.
    keys = [key for key, _ in pairs]
    if len(keys) != len(set(keys)):
        raise TelegramAuthError("Telegram initData parametrlarida takrorlanish bor.")

    values = dict(pairs)

    received_hash = values.pop("hash", None)

    if not isinstance(received_hash, str) or not HASH_PATTERN.fullmatch(received_hash):
        raise TelegramAuthError("Telegram imzosi formati noto‘g‘ri.")

    auth_date_raw = values.get("auth_date")

    if not isinstance(auth_date_raw, str) or not AUTH_DATE_PATTERN.fullmatch(auth_date_raw):
        raise TelegramAuthError("auth_date noto‘g‘ri.")

    auth_date = int(auth_date_raw)
    now = int(time.time())

    if (
        auth_date <= 0
        or now - auth_date > settings.telegram_auth_max_age
        or auth_date > now + 60
    ):
        raise TelegramAuthError(
            "Telegram sessiyasi eskirgan. Mini App'ni qayta oching."
        )

    data_check_string = "\n".join(
        f"{key}={value}" for key, value in sorted(values.items())
    )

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

    if not hmac.compare_digest(calculated, received_hash):
        raise TelegramAuthError("Telegram imzosi tasdiqlanmadi.")

    try:
        user = json.loads(values.get("user", "{}"))
    except (json.JSONDecodeError, TypeError) as exc:
        raise TelegramAuthError("Telegram user ma’lumoti noto‘g‘ri.") from exc

    if not isinstance(user, dict):
        raise TelegramAuthError("Telegram foydalanuvchisi aniqlanmadi.")

    user_id = user.get("id")

    if isinstance(user_id, bool) or not isinstance(user_id, int) or user_id <= 0:
        raise TelegramAuthError("Telegram foydalanuvchi ID raqami noto‘g‘ri.")

    return user
