from pydantic import BaseModel, Field, field_validator


class TelegramAuthRequest(BaseModel):
    init_data: str = Field(min_length=1, max_length=10000)


class OrderCreate(BaseModel):
    product: str = Field(pattern="^(stars|premium|gift|boost)$")
    target: str = Field(min_length=2, max_length=128)
    quantity: int = Field(default=1, ge=1, le=100000)

    @field_validator("target")
    @classmethod
    def clean_target(cls, value: str) -> str:
        value = value.strip().lstrip("@").strip()
        if len(value) < 2 or not value.isprintable():
            raise ValueError("Telegram username yoki manzilni kiriting.")
        return value
