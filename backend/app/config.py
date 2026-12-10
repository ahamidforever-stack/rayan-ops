from functools import lru_cache

from pydantic import model_validator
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
    # payments: "fake" never talks to Stripe (development and tests); "stripe" uses the real API
    payments_provider: str = "fake"
    stripe_secret_key: str = ""
    stripe_webhook_secret: str = ""
    stripe_allow_live: bool = False  # live keys are refused unless this is deliberately set
    public_base_url: str = "http://localhost:5173"  # where Stripe sends people back to
    # push notifications for parents: "fake" records only (development and tests), "webpush" sends
    # for real, "off" sends nothing. Keys: python -m app.services.push_keys (see the runbook).
    push_provider: str = ""  # empty = "fake" in development and tests, "off" in production
    vapid_public_key: str = ""
    vapid_private_key: str = ""
    vapid_subject: str = "mailto:office@example.org"
    # store app notifications through Firebase Cloud Messaging (covers iPhone and Android):
    # "fake" records only, "fcm" sends for real, "off" sends nothing.
    native_push_provider: str = ""  # empty = "fake" in development and tests, "off" in production
    fcm_project_id: str = ""
    fcm_service_account_file: str = ""  # path to the service account JSON file, never in the repo
    # store app links (Universal Links and App Links). Empty = the files answer "not found".
    ios_app_id: str = ""  # team id + "." + bundle id, for example ABCDE12345.org.example.rayan
    android_package: str = ""
    android_cert_sha256: str = (
        ""  # comma-separated SHA-256 fingerprints of the signing certificates
    )
    session_hours: int = 12
    upload_dir: str = "uploads"

    @model_validator(mode="after")
    def _push_default(self) -> "Config":
        if not self.push_provider:
            self.push_provider = "off" if self.env == "production" else "fake"
        if not self.native_push_provider:
            self.native_push_provider = "off" if self.env == "production" else "fake"
        return self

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
        if self.push_provider not in ("off", "webpush"):
            problems.append("PUSH_PROVIDER must be webpush or off in production")
        if self.push_provider == "webpush" and not (
            self.vapid_public_key and self.vapid_private_key
        ):
            problems.append("VAPID_PUBLIC_KEY and VAPID_PRIVATE_KEY are needed when PUSH_PROVIDER=webpush")  # fmt: skip
        if self.native_push_provider not in ("off", "fcm"):
            problems.append("NATIVE_PUSH_PROVIDER must be fcm or off in production")
        if self.native_push_provider == "fcm" and not (
            self.fcm_project_id and self.fcm_service_account_file
        ):
            problems.append("FCM_PROJECT_ID and FCM_SERVICE_ACCOUNT_FILE are needed when NATIVE_PUSH_PROVIDER=fcm")  # fmt: skip
        if self.payments_provider not in ("fake", "stripe"):
            problems.append("PAYMENTS_PROVIDER must be fake or stripe")
        if self.payments_provider == "stripe":
            if not self.stripe_secret_key:
                problems.append("STRIPE_SECRET_KEY is needed when PAYMENTS_PROVIDER=stripe")
            if not self.stripe_webhook_secret:
                problems.append("STRIPE_WEBHOOK_SECRET is needed when PAYMENTS_PROVIDER=stripe")
            if (
                self.stripe_secret_key.startswith(("sk_live_", "rk_live_"))
                and not self.stripe_allow_live
            ):
                problems.append("a live Stripe key was given but STRIPE_ALLOW_LIVE is not set (test mode only until approved)")  # fmt: skip
            if not self.public_base_url.startswith("https://"):
                problems.append("PUBLIC_BASE_URL must be an https address in production")
        return problems


@lru_cache
def get_config() -> Config:
    return Config()
