"""System and configuration status service."""

from sqlalchemy.orm import Session

from app.config import Settings
from app.database.session import verify_database_mode
from app.models.demo import DemoProfile
from app.schemas.system import (
    ConfigStatusResponse,
    IntegrationStatus,
    TimingConfigStatus,
)
from app.services import scheduler


def get_config_status(settings: Settings, db: Session) -> ConfigStatusResponse:
    """
    Build a sanitized configuration status summary.

    Never returns raw connection strings, API keys, credentials, or file paths.
    Never reports 'postgresql' unless live connectivity is verified.
    """
    active_db_mode, db_connected = verify_database_mode(db)
    if db_connected:
        try:
            demo_count = db.query(DemoProfile).count()
            db_initialized = True
        except Exception:
            demo_count = 0
            db_initialized = False
    else:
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

    timing = TimingConfigStatus(
        sos_cancel_window_sec=settings.sos_cancel_window_sec,
        sos_contact_interval_sec=settings.sos_contact_interval_sec,
        medicine_later_min=settings.medicine_later_min,
        medicine_no_response_sec=settings.medicine_no_response_sec,
        checkin_retry_sec=settings.checkin_retry_sec,
        checkin_max_reminders=settings.checkin_max_reminders,
        ack_token_ttl_min=settings.ack_token_ttl_min,
        scheduler_poll_sec=settings.scheduler_poll_sec,
        scheduler_enabled=settings.scheduler_enabled,
        voice_confidence_threshold=settings.voice_confidence_threshold,
    )

    return ConfigStatusResponse(
        application=settings.app_name,
        app_mode=settings.app_env,
        demo_mode=settings.is_demo_mode,
        configured_database_mode=settings.database_mode,
        active_database_mode=active_db_mode,
        database_initialized=db_initialized,
        demo_profiles_count=demo_count,
        scheduler_running=scheduler.is_running(),
        integrations=integrations,
        timing=timing,
    )
