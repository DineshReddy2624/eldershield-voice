"""Configuration settings for ElderShield Voice backend."""

from functools import lru_cache
from typing import List
from pydantic_settings import BaseSettings, SettingsConfigDict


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

    # Authentication configuration (demo default provided so app starts without .env)
    jwt_secret_key: str = "eldershield-demo-secret-change-in-production"
    jwt_expire_minutes: int = 60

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


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()
