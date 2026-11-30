"""Shared pytest fixtures: isolated temp-file SQLite DB, controllable clock, seed helpers, and auth."""

from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, Generator, List, Optional, Tuple

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

import app.database.session as session_module
from app.config import Settings, get_settings
from app.database.session import _build_sqlite_engine, get_db, init_db
from app.main import app
from app.models import ElderProfile, FamilyContact, Medicine, Schedule


class ControllableClock:
    """Deterministic UTC clock fixture for time-driven workflow tests without sleeping."""

    def __init__(self, initial: Optional[datetime] = None) -> None:
        if initial is not None:
            self.current = initial
        else:
            now_ist_date = datetime.now(timezone.utc).astimezone(
                __import__("zoneinfo").ZoneInfo("Asia/Kolkata")
            ).date()
            from app.core.time import combine_local_slot_to_utc

            self.current = combine_local_slot_to_utc(now_ist_date, "08:30", "Asia/Kolkata")

    def now(self) -> datetime:
        return self.current

    def set(self, target: datetime) -> datetime:
        self.current = (
            target.replace(tzinfo=timezone.utc)
            if target.tzinfo is None
            else target.astimezone(timezone.utc)
        )
        return self.current

    def advance(self, **kwargs: Any) -> datetime:
        self.current = self.current + timedelta(**kwargs)
        return self.current


@pytest.fixture(autouse=True)
def isolated_sqlite_db(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Generator[Tuple[Engine, sessionmaker], None, None]:
    """Provide a fresh temp-file SQLite DB per test and override get_db."""
    db_file = tmp_path / "test_eldershield.db"
    test_engine = _build_sqlite_engine(str(db_file))
    TestingSessionLocal = sessionmaker(
        autocommit=False,
        autoflush=False,
        bind=test_engine,
        future=True,
    )

    monkeypatch.setattr(session_module, "engine", test_engine)
    monkeypatch.setattr(session_module, "SessionLocal", TestingSessionLocal)
    monkeypatch.setattr(session_module, "ACTIVE_DATABASE_MODE", "sqlite")

    init_db(target_engine=test_engine, session_factory=TestingSessionLocal)

    def override_get_db() -> Generator[Session, None, None]:
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    try:
        yield test_engine, TestingSessionLocal
    finally:
        app.dependency_overrides.clear()
        test_engine.dispose()


@pytest.fixture()
def db_engine(isolated_sqlite_db: Tuple[Engine, sessionmaker]) -> Engine:
    """Return the per-test isolated SQLite SQLAlchemy engine."""
    engine, _ = isolated_sqlite_db
    return engine


@pytest.fixture()
def db_session(
    isolated_sqlite_db: Tuple[Engine, sessionmaker],
) -> Generator[Session, None, None]:
    """Return an open SQLAlchemy Session backed by the per-test isolated SQLite DB."""
    _, TestingSessionLocal = isolated_sqlite_db
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()


@pytest.fixture()
def clock() -> ControllableClock:
    """Return a deterministic controllable UTC clock starting at 2026-11-29T03:00:00Z."""
    return ControllableClock()


@pytest.fixture()
def short_timing_settings() -> Settings:
    """Return Settings with scheduler disabled and short deterministic demo intervals."""
    return Settings(
        _env_file=None,
        app_env="demo",
        scheduler_enabled=False,
        sos_cancel_window_sec=1,
        sos_contact_interval_sec=2,
        medicine_later_min=15,
        medicine_no_response_sec=2,
        checkin_retry_sec=2,
        checkin_max_reminders=2,
        ack_token_ttl_min=10,
        voice_confidence_threshold=0.6,
    )


@pytest.fixture()
def client(
    isolated_sqlite_db: Tuple[Engine, sessionmaker],
) -> Generator[TestClient, None, None]:
    """Return a FastAPI TestClient wired to the per-test isolated SQLite DB."""
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture()
def client_no_scheduler(
    isolated_sqlite_db: Tuple[Engine, sessionmaker],
    monkeypatch: pytest.MonkeyPatch,
) -> Generator[TestClient, None, None]:
    """Return a TestClient with background scheduler disabled for deterministic tick tests."""
    monkeypatch.setenv("SCHEDULER_ENABLED", "false")
    get_settings.cache_clear()
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        get_settings.cache_clear()


@pytest.fixture()
def fast_client(
    isolated_sqlite_db: Tuple[Engine, sessionmaker],
    short_timing_settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> Generator[TestClient, None, None]:
    """Return a TestClient wired to short_timing_settings and SCHEDULER_ENABLED=false."""
    monkeypatch.setenv("SCHEDULER_ENABLED", "false")
    get_settings.cache_clear()
    app.dependency_overrides[get_settings] = lambda: short_timing_settings
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.pop(get_settings, None)
        get_settings.cache_clear()


@pytest.fixture()
def seeded_elder(db_session: Session) -> ElderProfile:
    """Return the deterministically seeded demo elder profile."""
    elder = db_session.query(ElderProfile).order_by(ElderProfile.id.asc()).first()
    assert elder is not None
    return elder


@pytest.fixture()
def seeded_contacts(
    db_session: Session, seeded_elder: ElderProfile
) -> List[FamilyContact]:
    """Return the 3 seeded priority contacts for the demo elder."""
    return (
        db_session.query(FamilyContact)
        .filter(FamilyContact.elder_id == seeded_elder.id)
        .order_by(FamilyContact.priority.asc())
        .all()
    )


@pytest.fixture()
def seeded_medicines(
    db_session: Session, seeded_elder: ElderProfile
) -> List[Medicine]:
    """Return the 2 seeded medicines for the demo elder."""
    return (
        db_session.query(Medicine)
        .filter(Medicine.elder_id == seeded_elder.id)
        .order_by(Medicine.id.asc())
        .all()
    )


@pytest.fixture()
def seeded_schedules(
    db_session: Session, seeded_elder: ElderProfile
) -> List[Schedule]:
    """Return the 2 seeded schedules (MEDICINE and CHECKIN) for the demo elder."""
    return (
        db_session.query(Schedule)
        .filter(Schedule.elder_id == seeded_elder.id)
        .order_by(Schedule.id.asc())
        .all()
    )


@pytest.fixture()
def auth_session(client_no_scheduler: TestClient) -> Dict[str, Any]:
    """Register and verify an authenticated family user and return token + headers."""
    resp = client_no_scheduler.post(
        "/api/auth/register",
        json={
            "full_name": "Auth Caregiver",
            "email": "auth-fixture@example.com",
            "password": "StrongPassword123!",
            "confirm_password": "StrongPassword123!",
            "preferred_language": "en",
        },
    )
    assert resp.status_code == 201
    ver = client_no_scheduler.post(
        "/api/auth/verify-otp",
        json={"email": "auth-fixture@example.com", "otp": resp.json()["demo_otp"]},
    )
    assert ver.status_code == 200
    data = ver.json()
    return {
        "user": data["user"],
        "access_token": data["access_token"],
        "headers": {"Authorization": f"Bearer {data['access_token']}"},
    }
