from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Config(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    env: str = "development"  # development | test | production
    database_url: str = "sqlite:///./dev.db"
    secret_key: str = "dev-only-change-me"
    email_provider: str = "console"  # console | memory | postmark
    postmark_token: str = ""
    sms_enabled: bool = False
    seed_password: str = "ChangeMe!2026"
    session_hours: int = 12
    upload_dir: str = "uploads"

    @property
    def is_production(self) -> bool:
        return self.env == "production"


@lru_cache
def get_config() -> Config:
    return Config()
