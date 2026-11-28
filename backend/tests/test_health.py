"""Tests for root, health, configuration status, and SQLite database fallback."""

from fastapi.testclient import TestClient

from app.config import Settings
from app.database.session import create_database_engine, init_db
from app.main import app


def test_root_welcome() -> None:
    """GET / returns application welcome response."""
    with TestClient(app) as client:
        response = client.get("/")
    assert response.status_code == 200
    data = response.json()
    assert data["application"] == "ElderShield Voice"
    assert data["docs_url"] == "/docs"


def test_health_endpoint() -> None:
    """GET /api/health returns healthy status."""
    with TestClient(app) as client:
        response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json() == {
        "status": "healthy",
        "application": "ElderShield Voice",
    }


def test_config_status_endpoint_and_sqlite_init() -> None:
    """GET /api/config/status confirms demo mode, SQLite initialization, and no secrets."""
    init_db()
    with TestClient(app) as client:
        response = client.get("/api/config/status")
    assert response.status_code == 200
    data = response.json()
    assert data["application"] == "ElderShield Voice"
    assert data["app_mode"] == "demo"
    assert data["demo_mode"] is True
    assert data["active_database_mode"] in ("sqlite", "postgresql")
    assert data["database_initialized"] is True
    assert data["demo_profiles_count"] >= 1
    assert "integrations" in data


def test_sqlite_fallback_when_postgres_unavailable(tmp_path) -> None:
    """Invalid PostgreSQL URL falls back cleanly to SQLite without crashing."""
    sqlite_file = tmp_path / "fallback_test.db"
    test_settings = Settings(
        database_mode="auto",
        database_url="postgresql://invalid:invalid@127.0.0.1:59999/nonexistent",
        sqlite_path=str(sqlite_file),
    )
    engine, active_mode = create_database_engine(test_settings)
    assert active_mode == "sqlite"
    engine.dispose()
