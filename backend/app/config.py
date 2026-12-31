from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    bot_token: str
    admin_ids: str = ""
    database_url: str
    webapp_url: str = "https://example.com"
    # Vergul bilan ajratilgan origin'lar (faqat sxema va domen, yo'lsiz).
    cors_origins: str = "https://tilakova.github.io"
    stars_price_uzs: int = 220
    # Premium kartalaridagi emoji shu paketdan olinadi (t.me/addemoji/...).
    premium_emoji_set: str = "DMJEmojiPremium"
    api_host: str = "0.0.0.0"
    api_port: int = 8000
    telegram_auth_max_age: int = 3600

    @property
    def admins(self) -> set[int]:
        result: set[int] = set()
        for item in self.admin_ids.split(","):
            item = item.strip()
            if item.isdigit():
                result.add(int(item))
        return result

    @property
    def cors_origin_list(self) -> list[str]:
        origins = (item.strip().rstrip("/") for item in self.cors_origins.split(","))
        return [origin for origin in origins if origin and origin != "*"]


@lru_cache
def get_settings() -> Settings:
    return Settings()
