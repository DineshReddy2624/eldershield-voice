"""Tests for Adult registration, email OTP verification, login, and profile endpoints."""

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database.session import Base, get_db
from app.main import app


def _make_isolated_client(tmp_path):
    """Create a TestClient backed by an isolated temporary SQLite database."""
    db_path = tmp_path / "auth_test.db"
    test_engine = create_engine(
        f"sqlite:///{db_path.as_posix()}",
        connect_args={"check_same_thread": False},
        future=True,
    )
    TestingSessionLocal = sessionmaker(
        autocommit=False, autoflush=False, bind=test_engine, future=True
    )
    Base.metadata.create_all(bind=test_engine)

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    return TestClient(app), test_engine


def test_register_otp_verify_login_and_me_flow(tmp_path) -> None:
    """Registering an Adult issues an OTP; unverified login fails; verify-otp activates and issues JWT."""
    client, test_engine = _make_isolated_client(tmp_path)
    try:
        register_payload = {
            "full_name": "Ananya Reddy",
            "email": "Ananya@Example.com",
            "password": "StrongPassword123!",
            "confirm_password": "StrongPassword123!",
            "preferred_language": "te",
            "phone_number": "+919876543210",
        }
        reg_resp = client.post("/api/auth/register", json=register_payload)
        assert reg_resp.status_code == 201
        reg_data = reg_resp.json()
        assert reg_data["verification_required"] is True
        assert reg_data["email"] == "ananya@example.com"
        assert reg_data["delivery_mode"] == "demo"
        otp = reg_data["demo_otp"]
        assert otp and len(otp) == 6

        # Unverified login must be rejected
        unverified_login = client.post(
            "/api/auth/login",
            json={"email": "ananya@example.com", "password": "StrongPassword123!"},
        )
        assert unverified_login.status_code == 403
        assert unverified_login.json()["code"] == "EMAIL_NOT_VERIFIED"

        # Verify OTP
        verify_resp = client.post(
            "/api/auth/verify-otp",
            json={"email": "ananya@example.com", "otp": otp},
        )
        assert verify_resp.status_code == 200
        verify_data = verify_resp.json()
        assert verify_data["token_type"] == "bearer"
        assert verify_data["access_token"]
        assert verify_data["user"]["role"] == "family"
        assert verify_data["user"]["is_email_verified"] is True
        assert "hashed_password" not in verify_data["user"]

        # Duplicate verified email should be rejected with 409
        dup_resp = client.post("/api/auth/register", json=register_payload)
        assert dup_resp.status_code == 409

        # Login with valid credentials
        login_resp = client.post(
            "/api/auth/login",
            json={"email": "ananya@example.com", "password": "StrongPassword123!"},
        )
        assert login_resp.status_code == 200
        token = login_resp.json()["access_token"]

        # Access protected /api/auth/me endpoint
        me_resp = client.get(
            "/api/auth/me",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert me_resp.status_code == 200
        assert me_resp.json()["full_name"] == "Ananya Reddy"
        assert me_resp.json()["role"] == "family"
    finally:
        app.dependency_overrides.clear()
        test_engine.dispose()


def test_login_invalid_password_and_invalid_token(tmp_path) -> None:
    """Wrong password returns 401 and invalid/missing bearer tokens are rejected."""
    client, test_engine = _make_isolated_client(tmp_path)
    try:
        reg = client.post(
            "/api/auth/register",
            json={
                "full_name": "Ananya Reddy",
                "email": "ananya@example.com",
                "password": "ValidPassword123!",
                "confirm_password": "ValidPassword123!",
                "preferred_language": "en",
            },
        )
        otp = reg.json()["demo_otp"]
        client.post(
            "/api/auth/verify-otp",
            json={"email": "ananya@example.com", "otp": otp},
        )

        bad_login = client.post(
            "/api/auth/login",
            json={"email": "ananya@example.com", "password": "WrongPassword!"},
        )
        assert bad_login.status_code == 401

        client.cookies.clear()
        no_token = client.get("/api/auth/me")
        assert no_token.status_code == 401
        assert no_token.json()["code"] == "UNAUTHORIZED"

        bad_token = client.get(
            "/api/auth/me",
            headers={"Authorization": "Bearer invalid.jwt.token"},
        )
        assert bad_token.status_code == 401
        assert bad_token.json()["code"] == "UNAUTHORIZED"
    finally:
        app.dependency_overrides.clear()
        test_engine.dispose()


def test_me_accepts_swagger_double_bearer_prefix_and_openapi_security(tmp_path) -> None:
    """Swagger HTTPBearer schema is configured cleanly and tolerates a pasted Bearer prefix."""
    client, test_engine = _make_isolated_client(tmp_path)
    try:
        reg_resp = client.post(
            "/api/auth/register",
            json={
                "full_name": "Lakshmi Caregiver",
                "email": "caregiver@example.com",
                "password": "StrongPassword123!",
                "confirm_password": "StrongPassword123!",
                "preferred_language": "en",
                "phone_number": "+919876543210",
            },
        )
        assert reg_resp.status_code == 201
        verify_resp = client.post(
            "/api/auth/verify-otp",
            json={"email": "caregiver@example.com", "otp": reg_resp.json()["demo_otp"]},
        )
        token = verify_resp.json()["access_token"]

        double_prefix_resp = client.get(
            "/api/auth/me",
            headers={"Authorization": f"Bearer Bearer {token}"},
        )
        assert double_prefix_resp.status_code == 200
        assert double_prefix_resp.json()["email"] == "caregiver@example.com"

        openapi = client.get("/openapi.json").json()
        schemes = openapi["components"]["securitySchemes"]
        assert schemes["HTTPBearer"] == {"type": "http", "scheme": "bearer"}
        me_op = openapi["paths"]["/api/auth/me"]["get"]
        assert {"HTTPBearer": []} in me_op["security"]
    finally:
        app.dependency_overrides.clear()
        test_engine.dispose()
