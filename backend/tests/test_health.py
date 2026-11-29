"""Tests for root, health, configuration status, SQLite fallback, and strict PostgreSQL mode."""

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.database.session import (
    build_postgres_connect_args,
    create_database_engine,
    normalize_postgres_url,
)


def test_root_welcome(client: TestClient) -> None:
    """GET / returns application welcome response."""
    response = client.get("/")
    assert response.status_code == 200
    data = response.json()
    assert data["application"] == "ElderShield Voice"
    assert data["docs_url"] == "/docs"


def test_health_endpoint(client: TestClient) -> None:
    """GET /api/health returns healthy status and active database state."""
    response = client.get("/api/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "healthy"
    assert data["application"] == "ElderShield Voice"
    assert data["database"] == "sqlite"
    assert data["database_connected"] is True


def test_config_status_endpoint_and_sqlite_init(client: TestClient) -> None:
    """GET /api/config/status confirms demo mode, SQLite initialization, timing, and no secrets."""
    response = client.get("/api/config/status")
    assert response.status_code == 200
    data = response.json()
    assert data["application"] == "ElderShield Voice"
    assert data["app_mode"] == "demo"
    assert data["demo_mode"] is True
    assert data["active_database_mode"] == "sqlite"
    assert data["database_initialized"] is True
    assert data["demo_profiles_count"] >= 1
    assert "integrations" in data
    assert data["timing"] == {
        "sos_cancel_window_sec": 5,
        "sos_contact_interval_sec": 15,
        "medicine_later_min": 15,
        "medicine_no_response_sec": 20,
        "checkin_retry_sec": 20,
        "checkin_max_reminders": 2,
        "ack_token_ttl_min": 60,
        "scheduler_poll_sec": 2,
        "scheduler_enabled": True,
        "voice_confidence_threshold": 0.6,
    }


def test_sqlite_explicit_mode(tmp_path) -> None:
    """Explicit DATABASE_MODE=sqlite initializes SQLite cleanly."""
    sqlite_file = tmp_path / "explicit_sqlite.db"
    test_settings = Settings(
        database_mode="sqlite",
        database_url="",
        sqlite_path=str(sqlite_file),
    )
    engine, active_mode = create_database_engine(test_settings)
    assert active_mode == "sqlite"
    engine.dispose()


def test_sqlite_fallback_when_postgres_unavailable_in_auto_mode(tmp_path) -> None:
    """In DATABASE_MODE=auto, an unreachable PostgreSQL URL falls back to SQLite."""
    sqlite_file = tmp_path / "fallback_test.db"
    test_settings = Settings(
        database_mode="auto",
        database_url="postgresql://invalid:invalid@127.0.0.1:59999/nonexistent",
        sqlite_path=str(sqlite_file),
    )
    engine, active_mode = create_database_engine(test_settings)
    assert active_mode == "sqlite"
    engine.dispose()


def test_postgres_url_normalization_and_ssl_args() -> None:
    """Legacy postgres:// scheme is normalized and remote hosts enforce sslmode=require."""
    normalized = normalize_postgres_url(
        "postgres://user:pass@aws-0-ap-south-1.pooler.supabase.com:5432/postgres"
    )
    assert normalized.startswith("postgresql://")

    remote_args = build_postgres_connect_args(normalized)
    assert remote_args["sslmode"] == "require"
    assert remote_args["connect_timeout"] == 10

    explicit_ssl_args = build_postgres_connect_args(f"{normalized}?sslmode=verify-full")
    assert "sslmode" not in explicit_ssl_args


def test_postgresql_mode_missing_url_raises_error(tmp_path) -> None:
    """DATABASE_MODE=postgresql without DATABASE_URL must fail clearly, not fall back."""
    test_settings = Settings(
        database_mode="postgresql",
        database_url="",
        sqlite_path=str(tmp_path / "should_not_exist.db"),
    )
    with pytest.raises(RuntimeError, match="DATABASE_URL is not configured"):
        create_database_engine(test_settings)


def test_postgresql_mode_unreachable_raises_without_leaking_credentials(tmp_path) -> None:
    """DATABASE_MODE=postgresql must fail loudly on connection error and never leak secrets."""
    secret_password = "SuperSecretPassword123!"
    test_settings = Settings(
        database_mode="postgresql",
        database_url=f"postgresql://postgres:{secret_password}@127.0.0.1:59999/postgres?sslmode=disable",
        sqlite_path=str(tmp_path / "should_not_exist.db"),
    )
    with pytest.raises(RuntimeError) as exc_info:
        create_database_engine(test_settings)

    error_message = str(exc_info.value)
    assert "PostgreSQL connection failed" in error_message
    assert secret_password not in error_message
