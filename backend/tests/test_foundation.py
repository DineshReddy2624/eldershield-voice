"""Foundation tests for zero-env boot, config status security, SQLite PRAGMAs, UTC helpers, and log redaction."""

from datetime import datetime, timedelta, timezone
import logging
from pathlib import Path
from typing import Any, Dict, List, Tuple

from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest
from sqlalchemy import text
from sqlalchemy.orm import Session, sessionmaker

import app.database.session as session_module
from app.config import Settings, get_settings
from app.core.exceptions import redact_log_path, register_exception_handlers
from app.core.time import ensure_utc, format_utc_iso, utcnow
from app.database.session import (
    Base,
    attach_sqlite_pragmas,
    create_database_engine,
    get_db,
    init_db,
    verify_database_mode,
)
from app.main import create_application
from app.models.user import User
from app.schemas.auth import UserResponse
from app.services.system_service import get_config_status


def _collect_keys_and_strings(obj: Any) -> Tuple[List[str], List[str]]:
    """Recursively collect all dictionary keys and string values from a JSON payload."""
    keys: List[str] = []
    strings: List[str] = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            keys.append(str(k).lower())
            sub_k, sub_s = _collect_keys_and_strings(v)
            keys.extend(sub_k)
            strings.extend(sub_s)
    elif isinstance(obj, list):
        for item in obj:
            sub_k, sub_s = _collect_keys_and_strings(item)
            keys.extend(sub_k)
            strings.extend(sub_s)
    elif isinstance(obj, str):
        strings.append(obj)
    return keys, strings


def test_app_boots_with_no_env_vars_or_dotenv(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Application boots in Demo Mode with SQLite when no .env or env vars are set."""
    env_vars_to_clear = [
        "APP_ENV",
        "DEBUG",
        "DATABASE_MODE",
        "DATABASE_URL",
        "SQLITE_PATH",
        "CORS_ORIGINS",
        "JWT_SECRET_KEY",
        "JWT_EXPIRE_MINUTES",
        "OPENAI_API_KEY",
        "GEMINI_API_KEY",
        "SUPABASE_URL",
        "SUPABASE_ANON_KEY",
        "TWILIO_ACCOUNT_SID",
        "SOS_CANCEL_WINDOW_SEC",
        "SOS_CONTACT_INTERVAL_SEC",
        "MEDICINE_LATER_MIN",
        "MEDICINE_NO_RESPONSE_SEC",
        "CHECKIN_RETRY_SEC",
        "CHECKIN_MAX_REMINDERS",
        "ACK_TOKEN_TTL_MIN",
        "SCHEDULER_POLL_SEC",
        "SCHEDULER_ENABLED",
        "VOICE_CONFIDENCE_THRESHOLD",
    ]
    for var in env_vars_to_clear:
        monkeypatch.delenv(var, raising=False)

    monkeypatch.chdir(tmp_path)
    get_settings.cache_clear()
    try:
        clean_settings = Settings(_env_file=None, sqlite_path=str(tmp_path / "boot.db"))
        assert clean_settings.app_env == "demo"
        assert clean_settings.is_demo_mode is True
        assert clean_settings.sos_cancel_window_sec == 5
        assert clean_settings.sos_contact_interval_sec == 15
        assert clean_settings.medicine_later_min == 15
        assert clean_settings.medicine_no_response_sec == 20
        assert clean_settings.checkin_retry_sec == 20
        assert clean_settings.checkin_max_reminders == 2
        assert clean_settings.ack_token_ttl_min == 60
        assert clean_settings.scheduler_poll_sec == 2
        assert clean_settings.scheduler_enabled is True
        assert clean_settings.voice_confidence_threshold == 0.6

        boot_engine, mode = create_database_engine(clean_settings)
        assert mode == "sqlite"
        BootSession = sessionmaker(autocommit=False, autoflush=False, bind=boot_engine, future=True)
        monkeypatch.setattr(session_module, "engine", boot_engine)
        monkeypatch.setattr(session_module, "SessionLocal", BootSession)
        monkeypatch.setattr(session_module, "ACTIVE_DATABASE_MODE", mode)

        boot_app = create_application()
        boot_app.dependency_overrides[get_settings] = lambda: clean_settings
        with TestClient(boot_app) as boot_client:
            health_resp = boot_client.get("/api/health")
            status_resp = boot_client.get("/api/config/status")

        assert health_resp.status_code == 200
        assert health_resp.json()["database"] == "sqlite"
        assert status_resp.status_code == 200
        assert status_resp.json()["active_database_mode"] == "sqlite"
        assert status_resp.json()["demo_mode"] is True
        boot_engine.dispose()
    finally:
        get_settings.cache_clear()


def test_config_status_contains_no_secret_like_keys_and_reports_actual_fallback_mode(
    client: TestClient, tmp_path: Path
) -> None:
    """Status output exposes no secret-like keys/values and reflects actual fallback SQLite mode."""
    resp = client.get("/api/config/status")
    assert resp.status_code == 200
    payload: Dict[str, Any] = resp.json()

    keys, strings = _collect_keys_and_strings(payload)
    forbidden_key_substrings = (
        "secret",
        "password",
        "passwd",
        "api_key",
        "database_url",
        "dsn",
        "private_key",
        "service_role",
        "anon_key",
        "jwt",
        "sqlite_path",
        "twilio_account_sid",
        "access_token",
        "raw_token",
    )
    for key in keys:
        for bad in forbidden_key_substrings:
            assert bad not in key, f"Unexpected secret-like key in status output: {key}"

    default_jwt_secret = Settings(_env_file=None).jwt_secret_key
    for val in strings:
        assert default_jwt_secret not in val
        assert "postgresql://" not in val
        assert "postgres://" not in val
        assert "sqlite:///" not in val

    # Even if database_mode='auto' with unreachable DATABASE_URL, status must report sqlite
    fallback_settings = Settings(
        _env_file=None,
        database_mode="auto",
        database_url="postgresql://user:supersecret@127.0.0.1:59999/db?sslmode=disable",
        sqlite_path=str(tmp_path / "fallback_status.db"),
    )
    fb_engine, fb_mode = create_database_engine(fallback_settings)
    assert fb_mode == "sqlite"
    FbSession = sessionmaker(autocommit=False, autoflush=False, bind=fb_engine, future=True)
    init_db(target_engine=fb_engine, session_factory=FbSession)
    with FbSession() as fb_db:
        status_obj = get_config_status(fallback_settings, fb_db)
    fb_engine.dispose()

    assert status_obj.configured_database_mode == "auto"
    assert status_obj.active_database_mode == "sqlite"
    assert status_obj.database_initialized is True


def test_verify_database_mode_never_claims_postgres_without_verified_connection() -> None:
    """If a PostgreSQL-dialect session cannot execute SELECT 1, never report 'postgresql'."""

    class _FakeDialect:
        name = "postgresql"

    class _FakeBind:
        dialect = _FakeDialect()

    class _FailingPostgresSession:
        def get_bind(self):
            return _FakeBind()

        def execute(self, *_args, **_kwargs):
            raise RuntimeError("connection refused")

    mode, connected = verify_database_mode(_FailingPostgresSession())  # type: ignore[arg-type]
    assert connected is False
    assert mode != "postgresql"


def test_sqlite_pragma_foreign_keys_and_wal_enabled(db_session: Session) -> None:
    """SQLite connections run PRAGMA foreign_keys=ON and PRAGMA journal_mode=WAL."""
    fk_enabled = db_session.execute(text("PRAGMA foreign_keys")).scalar()
    journal_mode = db_session.execute(text("PRAGMA journal_mode")).scalar()
    assert fk_enabled == 1
    assert str(journal_mode).lower() == "wal"


def test_attach_sqlite_pragmas_skips_non_sqlite_dialects() -> None:
    """attach_sqlite_pragmas must never attach SQLite PRAGMA listeners to PostgreSQL engines."""

    class _FakeDialect:
        name = "postgresql"

    class _FakeEngine:
        dialect = _FakeDialect()

    fake_pg = _FakeEngine()
    assert attach_sqlite_pragmas(fake_pg) is fake_pg  # type: ignore[arg-type]


def test_ensure_utc_and_pydantic_iso_serialization(db_session: Session) -> None:
    """ensure_utc normalizes naive/offset datetimes and API schemas emit ISO 8601 UTC."""
    now = utcnow()
    assert now.tzinfo == timezone.utc

    naive = datetime(2026, 11, 29, 10, 30, 0)
    normalized_naive = ensure_utc(naive)
    assert normalized_naive.tzinfo == timezone.utc
    assert normalized_naive.hour == 10
    assert format_utc_iso(naive) == "2026-11-29T10:30:00Z"

    ist = timezone(timedelta(hours=5, minutes=30))
    aware_ist = datetime(2026, 11, 29, 16, 0, 0, tzinfo=ist)
    converted = ensure_utc(aware_ist)
    assert converted.tzinfo == timezone.utc
    assert converted.hour == 10
    assert converted.minute == 30
    assert ensure_utc(None) is None

    # Verify round-trip through SQLite (which strips tzinfo on read)
    user = User(
        full_name="UTC Test User",
        email="utc@example.com",
        hashed_password="pbkdf2_sha256$1$salt$hash",
        role="elder",
        preferred_language="en",
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)

    serialized = UserResponse.model_validate(user)
    assert serialized.created_at.tzinfo == timezone.utc
    json_payload = serialized.model_dump(mode="json")
    assert json_payload["created_at"].endswith("Z") or json_payload["created_at"].endswith("+00:00")


def test_500_logger_redacts_ack_token_paths(caplog: pytest.LogCaptureFixture) -> None:
    """Unhandled 500 handler must log /api/ack/[redacted] and never leak tokens or file paths."""
    assert redact_log_path("/api/ack/tok-secret-123") == "/api/ack/[redacted]"
    assert redact_log_path("/api/ack/tok-secret-123/extra?foo=bar") == "/api/ack/[redacted]"
    assert redact_log_path("/api/health?debug=1") == "/api/health"

    test_app = FastAPI()
    register_exception_handlers(test_app)

    @test_app.get("/api/ack/{token}")
    def boom_ack(token: str) -> None:
        raise RuntimeError(f"boom {token} +919876543210")

    raw_token = "super-secret-single-use-token-xyz"
    test_client = TestClient(test_app, raise_server_exceptions=False)
    with caplog.at_level(logging.ERROR, logger="eldershield"):
        response = test_client.get(f"/api/ack/{raw_token}?secret=1")

    assert response.status_code == 500
    assert response.json()["error"] == "Internal Server Error"

    eldershield_records = [r for r in caplog.records if r.name == "eldershield"]
    assert len(eldershield_records) == 1
    log_record = eldershield_records[0]
    log_msg = log_record.getMessage()

    assert "/api/ack/[redacted]" in log_msg
    assert raw_token not in log_msg
    assert "+919876543210" not in log_msg
    assert "exceptions.py" not in log_msg
    assert "C:\\" not in log_msg and "/app/" not in log_msg
    assert log_record.exc_info is None
