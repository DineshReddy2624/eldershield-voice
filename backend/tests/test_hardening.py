"""Tests for Step 11 hardening: non-demo JWT check, {detail, code} errors, CORS, phone masking, and config files."""

import logging
from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest

from app.config import DEMO_JWT_SECRET_DEFAULT, Settings, get_settings, validate_startup_security
from app.core.exceptions import mask_phone, register_exception_handlers
from app.main import create_application

REPO_ROOT = Path(__file__).resolve().parents[2]


def test_non_demo_mode_rejects_default_or_empty_jwt_secret(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Startup fails with a clear RuntimeError if APP_ENV != demo uses default or empty JWT_SECRET_KEY."""
    with pytest.raises(RuntimeError, match="JWT_SECRET_KEY"):
        validate_startup_security(Settings(_env_file=None, app_env="production"))

    with pytest.raises(RuntimeError, match="JWT_SECRET_KEY"):
        validate_startup_security(
            Settings(_env_file=None, app_env="production", jwt_secret_key="   ")
        )

    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("JWT_SECRET_KEY", DEMO_JWT_SECRET_DEFAULT)
    get_settings.cache_clear()
    try:
        with pytest.raises(RuntimeError, match="JWT_SECRET_KEY"):
            create_application()
    finally:
        get_settings.cache_clear()

    # Non-demo mode with explicit secret succeeds cleanly
    monkeypatch.setenv("JWT_SECRET_KEY", "prod-explicit-non-default-secret-999")
    get_settings.cache_clear()
    try:
        app = create_application()
        assert app.title == "ElderShield Voice"
    finally:
        get_settings.cache_clear()


def test_every_error_shape_includes_detail_and_code(
    client_no_scheduler: TestClient,
) -> None:
    """404, 405, 401, 409, 422, and 500 responses all return {detail, code}."""
    not_found = client_no_scheduler.get("/api/does-not-exist")
    assert not_found.status_code == 404
    assert not_found.json()["code"] == "NOT_FOUND"
    assert "detail" in not_found.json()

    method_not_allowed = client_no_scheduler.delete("/api/health")
    assert method_not_allowed.status_code == 405
    assert method_not_allowed.json()["code"] == "METHOD_NOT_ALLOWED"
    assert "detail" in method_not_allowed.json()

    # Auth conflict -> 409 with {detail, code}
    reg_payload = {
        "full_name": "Error Shape User",
        "email": "errorshape@example.com",
        "password": "StrongPassword123!",
        "confirm_password": "StrongPassword123!",
        "preferred_language": "en",
    }
    reg_res = client_no_scheduler.post("/api/auth/register", json=reg_payload)
    assert reg_res.status_code == 201
    assert client_no_scheduler.post(
        "/api/auth/verify-otp",
        json={"email": "errorshape@example.com", "otp": reg_res.json()["demo_otp"]},
    ).status_code == 200
    dup = client_no_scheduler.post("/api/auth/register", json=reg_payload)
    assert dup.status_code == 409
    assert dup.json()["code"] == "CONFLICT"
    assert "detail" in dup.json()

    # Auth unauthorized -> 401 with {detail, code}
    bad_login = client_no_scheduler.post(
        "/api/auth/login",
        json={"email": "errorshape@example.com", "password": "wrong"},
    )
    assert bad_login.status_code == 401
    assert bad_login.json()["code"] == "UNAUTHORIZED"

    # Oversized ack token (>128 chars) -> 422 with {detail, code}
    long_tok = client_no_scheduler.get("/api/ack/" + ("a" * 130))
    assert long_tok.status_code == 422
    assert long_tok.json()["code"] == "VALIDATION_ERROR"
    assert "detail" in long_tok.json()

    # 500 generic error -> {error, detail, code}
    err_app = FastAPI()
    register_exception_handlers(err_app)

    @err_app.get("/api/boom")
    def boom() -> None:
        raise RuntimeError("sensitive internal detail")

    err_resp = TestClient(err_app, raise_server_exceptions=False).get("/api/boom")
    assert err_resp.status_code == 500
    assert err_resp.json() == {
        "error": "Internal Server Error",
        "detail": "An unexpected error occurred.",
        "code": "INTERNAL_SERVER_ERROR",
    }


def test_cors_allows_configured_origin_and_blocks_unknown_origin(
    client_no_scheduler: TestClient,
) -> None:
    """CORS reflects configured origins only and omits header for unconfigured origins."""
    allowed = client_no_scheduler.get(
        "/api/health", headers={"Origin": "http://localhost:3000"}
    )
    assert allowed.status_code == 200
    assert allowed.headers.get("access-control-allow-origin") == "http://localhost:3000"

    blocked = client_no_scheduler.get(
        "/api/health", headers={"Origin": "https://evil.example.com"}
    )
    assert blocked.status_code == 200
    assert "access-control-allow-origin" not in blocked.headers


def test_phone_masking_and_log_filter(caplog: pytest.LogCaptureFixture) -> None:
    """mask_phone and _SensitiveLogFilter mask phone numbers in logs."""
    assert mask_phone("+91 98765 41234") == "+91 ******1234"
    assert mask_phone("+919876541234") == "+91 ******1234"
    assert mask_phone("9876541234") == "******1234"

    app_logger = logging.getLogger("eldershield")
    with caplog.at_level(logging.INFO, logger="eldershield"):
        app_logger.info("Simulated contact target +91 98765 41234 notified")

    msgs = [r.getMessage() for r in caplog.records if r.name == "eldershield"]
    assert any("******1234" in m for m in msgs)
    assert all("98765" not in m for m in msgs)


def test_hardening_files_dockerfile_gitignore_and_backend_env_example() -> None:
    """Verify Dockerfile non-root/single-worker, .dockerignore, .gitignore, and empty backend/.env.example."""
    dockerfile = (REPO_ROOT / "backend" / "Dockerfile").read_text(encoding="utf-8")
    assert "FROM python:3.11-slim" in dockerfile
    assert "USER appuser" in dockerfile
    assert "chown -R appuser:appgroup /app" in dockerfile
    assert "--workers 1" in dockerfile
    assert "${PORT:-8000}" in dockerfile

    dockerignore = (REPO_ROOT / "backend" / ".dockerignore").read_text(encoding="utf-8")
    for required in (".env", "data/", "__pycache__", ".pytest_cache", "tests/"):
        assert required in dockerignore

    gitignore = (REPO_ROOT / ".gitignore").read_text(encoding="utf-8")
    for required in (".env", "data/*.db", "*.db-wal", "*.db-shm"):
        assert required in gitignore

    env_example = (REPO_ROOT / "backend" / ".env.example").read_text(encoding="utf-8")
    non_comment_lines = [
        line.strip()
        for line in env_example.splitlines()
        if line.strip() and not line.strip().startswith("#")
    ]
    assert len(non_comment_lines) >= 10
    for line in non_comment_lines:
        assert "=" in line
        _, value = line.split("=", 1)
        assert value.strip() == "", f"backend/.env.example must have empty placeholder for {line}"
