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
    sms_provider: str = "console"  # console | memory | twilio (twilio only in production)
    twilio_account_sid: str = ""
    google_service_account_json: str = ""
    twilio_auth_token: str = ""
    seed_password: str = "ChangeMe!2026"
    # production: the first accounts, created by `python -m app.seed` (they must change the password)
    first_director_email: str = ""
    first_director_name: str = "Director"
    first_office_email: str = ""
    first_office_name: str = "Office Assistant"
    session_hours: int = 12
    upload_dir: str = "uploads"

    @property
    def is_production(self) -> bool:
        return self.env == "production"

    def production_problems(self) -> list[str]:
        """Things that must be fixed before the app may start in production."""
        problems = []
        if self.secret_key in ("dev-only-change-me", "") or len(self.secret_key) < 32:
            problems.append("SECRET_KEY must be set to a random value of at least 32 characters")
        if self.seed_password == "ChangeMe!2026":
            problems.append("SEED_PASSWORD must not be the default")
        if self.database_url.startswith("sqlite"):
            problems.append("DATABASE_URL must be PostgreSQL in production")
        if self.email_provider not in ("postmark", "console"):
            problems.append("EMAIL_PROVIDER must be postmark (or console while testing)")
        return problems


@lru_cache
def get_config() -> Config:
    return Config()
