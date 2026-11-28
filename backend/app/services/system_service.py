"""System and configuration status service."""

from sqlalchemy.orm import Session

from app.config import Settings
from app.database.session import ACTIVE_DATABASE_MODE
from app.models.demo import DemoProfile
from app.schemas.system import ConfigStatusResponse, IntegrationStatus


def get_config_status(settings: Settings, db: Session) -> ConfigStatusResponse:
    """
    Build a sanitized configuration status summary.

    Never returns raw connection strings, API keys, or credentials.
    """
    try:
        demo_count = db.query(DemoProfile).count()
        db_initialized = True
    except Exception:
        demo_count = 0
        db_initialized = False

    integrations = IntegrationStatus(
        supabase_configured=bool(
            settings.database_url.strip()
            or (settings.supabase_url.strip() and settings.supabase_anon_key.strip())
        ),
        openai_configured=bool(settings.openai_api_key.strip()),
        gemini_configured=bool(settings.gemini_api_key.strip()),
        twilio_configured=bool(settings.twilio_account_sid.strip()),
    )

    return ConfigStatusResponse(
        application=settings.app_name,
        app_mode=settings.app_env,
        demo_mode=settings.is_demo_mode,
        configured_database_mode=settings.database_mode,
        active_database_mode=ACTIVE_DATABASE_MODE,
        database_initialized=db_initialized,
        demo_profiles_count=demo_count,
        integrations=integrations,
    )
