"""Tests for user registration, login, and authenticated profile endpoints."""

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


def test_register_login_and_me_flow(tmp_path) -> None:
    """Registering a user returns a JWT token, allows login, and resolves /api/auth/me."""
    client, test_engine = _make_isolated_client(tmp_path)
    try:
        register_payload = {
            "full_name": "Lakshmi Devi",
            "email": "Lakshmi@Example.com",
            "password": "StrongPassword123!",
            "role": "elder",
            "preferred_language": "te",
            "phone_number": "+919876543210",
        }
        reg_resp = client.post("/api/auth/register", json=register_payload)
        assert reg_resp.status_code == 201
        reg_data = reg_resp.json()
        assert reg_data["token_type"] == "bearer"
        assert reg_data["access_token"]
        assert reg_data["user"]["email"] == "lakshmi@example.com"
        assert reg_data["user"]["preferred_language"] == "te"
        assert "hashed_password" not in reg_data["user"]

        # Duplicate email should be rejected with 409
        dup_resp = client.post("/api/auth/register", json=register_payload)
        assert dup_resp.status_code == 409

        # Login with valid credentials
        login_resp = client.post(
            "/api/auth/login",
            json={"email": "lakshmi@example.com", "password": "StrongPassword123!"},
        )
        assert login_resp.status_code == 200
        token = login_resp.json()["access_token"]

        # Access protected /api/auth/me endpoint
        me_resp = client.get(
            "/api/auth/me",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert me_resp.status_code == 200
        assert me_resp.json()["full_name"] == "Lakshmi Devi"
        assert me_resp.json()["role"] == "elder"
    finally:
        app.dependency_overrides.clear()
        test_engine.dispose()


def test_login_invalid_password_and_invalid_token(tmp_path) -> None:
    """Wrong password returns 401 and invalid/missing bearer tokens are rejected."""
    client, test_engine = _make_isolated_client(tmp_path)
    try:
        client.post(
            "/api/auth/register",
            json={
                "full_name": "Ananya Reddy",
                "email": "ananya@example.com",
                "password": "ValidPassword123!",
                "role": "family",
                "preferred_language": "en",
            },
        )

        bad_login = client.post(
            "/api/auth/login",
            json={"email": "ananya@example.com", "password": "WrongPassword!"},
        )
        assert bad_login.status_code == 401

        no_token = client.get("/api/auth/me")
        assert no_token.status_code == 401
        assert no_token.json()["code"] == "UNAUTHORIZED"
        assert no_token.headers.get("www-authenticate") == "Bearer"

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
                "full_name": "Lakshmi Devi",
                "email": "lakshmi@example.com",
                "password": "StrongPassword123!",
                "role": "elder",
                "preferred_language": "en",
                "phone_number": "+919876543210",
            },
        )
        assert reg_resp.status_code == 201
        token = reg_resp.json()["access_token"]

        double_prefix_resp = client.get(
            "/api/auth/me",
            headers={"Authorization": f"Bearer Bearer {token}"},
        )
        assert double_prefix_resp.status_code == 200
        assert double_prefix_resp.json()["email"] == "lakshmi@example.com"

        openapi = client.get("/openapi.json").json()
        schemes = openapi["components"]["securitySchemes"]
        assert schemes["HTTPBearer"] == {"type": "http", "scheme": "bearer"}
        me_op = openapi["paths"]["/api/auth/me"]["get"]
        assert {"HTTPBearer": []} in me_op["security"]
        assert "401" in me_op["responses"]
    finally:
        app.dependency_overrides.clear()
        test_engine.dispose()
