"""Configuration settings for ElderShield Voice backend."""

from functools import lru_cache
from typing import List
from pydantic_settings import BaseSettings, SettingsConfigDict

DEMO_JWT_SECRET_DEFAULT = "eldershield-demo-secret-change-in-production"


class Settings(BaseSettings):
    """Application settings loaded from environment variables with safe demo defaults."""

    app_name: str = "ElderShield Voice"
    app_version: str = "0.1.0"
    app_env: str = "demo"
    debug: bool = False

    # Database configuration
    database_mode: str = "auto"  # auto | sqlite | postgresql
    database_url: str = ""
    sqlite_path: str = "./data/eldershield.db"

    # CORS configuration
    cors_origins: str = "http://localhost:3000,http://localhost:5173,http://127.0.0.1:3000,http://127.0.0.1:5173"

    # Authentication configuration (demo-only fallback so Demo Mode boots without .env)
    jwt_secret_key: str = DEMO_JWT_SECRET_DEFAULT
    jwt_expire_minutes: int = 60
    elder_device_token_expire_minutes: int = 60
    elder_device_refresh_days: int = 30

    # Email / SMTP & OTP configuration
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_username: str = ""
    smtp_password: str = ""
    smtp_from: str = "no-reply@eldershield.local"
    smtp_use_tls: bool = True
    otp_expiry_minutes: int = 10
    otp_max_attempts: int = 5
    otp_resend_cooldown_seconds: int = 60

    # Pairing & frontend URL configuration
    pairing_expiry_minutes: int = 10
    frontend_base_url: str = "http://localhost:3000"

    # Core workflow and scheduler timing configuration (safe demo defaults)
    sos_cancel_window_sec: int = 5
    sos_contact_interval_sec: int = 15
    medicine_later_min: int = 15
    medicine_followup_min: int = 10
    medicine_max_retries: int = 1
    medicine_no_response_sec: int = 20
    checkin_retry_sec: int = 20
    checkin_max_reminders: int = 2
    ack_token_ttl_min: int = 60
    scheduler_poll_sec: int = 2
    scheduler_enabled: bool = True
    voice_confidence_threshold: float = 0.6

    # Optional external integration keys (never mandatory for startup)
    openai_api_key: str = ""
    gemini_api_key: str = ""
    supabase_url: str = ""
    supabase_anon_key: str = ""
    twilio_account_sid: str = ""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def cors_origin_list(self) -> List[str]:
        """Parse comma-separated CORS origins into a clean list without trailing slashes."""
        return [
            origin.strip().rstrip("/")
            for origin in self.cors_origins.split(",")
            if origin.strip()
        ]

    @property
    def is_demo_mode(self) -> bool:
        """Return True when running in demo mode."""
        return self.app_env.lower() == "demo"

    @property
    def smtp_configured(self) -> bool:
        """Return True when SMTP credentials are configured for real email delivery."""
        return bool(
            self.smtp_host.strip()
            and self.smtp_username.strip()
            and self.smtp_password.strip()
        )


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()


def validate_startup_security(settings: Settings) -> None:
    """Reject startup outside Demo Mode if JWT_SECRET_KEY is empty or still uses the demo default."""
    if settings.is_demo_mode:
        return
    secret = settings.jwt_secret_key.strip()
    if not secret or secret == DEMO_JWT_SECRET_DEFAULT:
        raise RuntimeError(
            "JWT_SECRET_KEY must be explicitly configured to a non-default secret when APP_ENV != 'demo'."
        )
