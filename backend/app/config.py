from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    bot_token: str
    admin_ids: str = ""
    database_url: str = "postgresql+asyncpg://nexar:nexar_password@db:5432/nexar_market"
    webapp_url: str = "https://example.com"
    stars_price_uzs: int = 220
    api_host: str = "0.0.0.0"
    api_port: int = 8000
    telegram_auth_max_age: int = 86400

    @property
    def admins(self) -> set[int]:
        result: set[int] = set()
        for item in self.admin_ids.split(","):
            item = item.strip()
            if item.isdigit():
                result.add(int(item))
        return result


@lru_cache
def get_settings() -> Settings:
    return Settings()
