from urllib.parse import urlparse

from pydantic import (
    BaseModel,
    Field,
    field_validator,
    model_validator,
)

from .telegram_profile import USERNAME_RE


class TelegramAuthRequest(BaseModel):
    init_data: str = Field(min_length=1, max_length=10000)


class TopupCreate(BaseModel):
    amount: int = Field(ge=1000, le=1000000000)


class OrderCreate(BaseModel):
    product: str = Field(pattern="^(stars|premium|gift|boost)$")
    target: str = Field(min_length=2, max_length=128)
    quantity: int = Field(default=1, ge=1, le=100000)
    duration_months: int | None = None
    gift_type: str | None = Field(
        default=None,
        min_length=2,
        max_length=80,
    )
    # Gift xaridida takroriy so'rovni aniqlash uchun.
    request_id: str | None = Field(
        default=None,
        min_length=8,
        max_length=64,
        pattern="^[A-Za-z0-9_-]+$",
    )

    @field_validator("target")
    @classmethod
    def clean_target(cls, value: str) -> str:
        value = value.strip()

        if not value:
            raise ValueError(
                "Telegram username yoki havola kiriting."
            )

        if value.startswith("@"):
            value = value[1:].strip()

        return value

    @model_validator(mode="after")
    def validate_product_fields(self):
        if self.product in {"stars", "premium", "gift"}:
            if not USERNAME_RE.fullmatch(self.target):
                raise ValueError(
                    "To‘g‘ri Telegram username kiriting "
                    "(5–32 belgi)."
                )

        if self.product == "stars":
            if not 50 <= self.quantity <= 100000:
                raise ValueError(
                    "Stars miqdori 50 dan 100 000 gacha "
                    "bo‘lishi kerak."
                )

        elif self.product == "premium":
            if self.duration_months not in {1, 3, 6, 12}:
                raise ValueError(
                    "Premium muddati 1, 3, 6 yoki 12 oy "
                    "bo‘lishi kerak."
                )

        elif self.product == "gift":
            if not self.gift_type or not self.gift_type.strip():
                raise ValueError("Gift turini kiriting.")

            self.gift_type = self.gift_type.strip()

        elif self.product == "boost":
            if not 1 <= self.quantity <= 100:
                raise ValueError(
                    "Boost miqdori 1 dan 100 gacha "
                    "bo‘lishi kerak."
                )

            candidate = self.target

            if candidate.startswith("t.me/"):
                candidate = "https://" + candidate

            parsed = urlparse(candidate)
            host = (parsed.hostname or "").lower()

            allowed_hosts = {
                "t.me",
                "www.t.me",
                "telegram.me",
                "www.telegram.me",
            }

            if (
                parsed.scheme not in {"http", "https"}
                or host not in allowed_hosts
            ):
                raise ValueError(
                    "Boost uchun t.me kanal yoki guruh "
                    "havolasini kiriting."
                )

            path = parsed.path.strip("/")

            if not path or len(path) > 100:
                raise ValueError(
                    "Telegram kanal yoki guruh havolasi noto‘g‘ri."
                )

            self.target = candidate

        return self
