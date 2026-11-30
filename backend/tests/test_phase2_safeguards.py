"""Phase 2 tests: DB unique schedule constraints, duplicate elder prevention, unpaired isolation, contact ownership, and migration safety."""

from datetime import timedelta
import sqlite3
from pathlib import Path

from fastapi.testclient import TestClient
import pytest
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.core.security import create_access_token
from app.core.time import utcnow
from app.main import app
from app.models import (
    ElderDevice,
    ElderFamilyLink,
    ElderProfile,
    Medicine,
    MedicineLog,
    MedicineStatus,
    Schedule,
    ScheduleKind,
    User,
)
from app.schemas.elders import ElderCreateRequest
from app.schemas.schedules import ScheduleCreateRequest
from app.services.elder_service import create_elder_profile, list_accessible_elders
from app.services.schedule_service import create_elder_schedule, list_elder_schedules


def test_duplicate_elder_prevention_and_same_name_distinct_relationship(db_session: Session) -> None:
    """Submitting the exact same elder twice is idempotent; distinct elders remain separate."""
    user = User(
        email="adult-dup@example.com",
        hashed_password="hash",
        full_name="Adult One",
        role="family",
        is_active=True,
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)

    payload = ElderCreateRequest(
        display_name="Lakshmi Devi",
        language="te",
        relationship_to_adult="Mother",
        phone_number="+919876543210",
    )
    first = create_elder_profile(payload, user, db_session)
    second = create_elder_profile(payload, user, db_session)
    assert first.id == second.id

    # A second legitimate elder with a different relationship/phone stays separate
    other = create_elder_profile(
        ElderCreateRequest(
            display_name="Lakshmi Devi",
            language="te",
            relationship_to_adult="Aunt",
            phone_number="+919876543299",
        ),
        user,
        db_session,
    )
    assert other.id != first.id
    accessible = list_accessible_elders(user=user, db=db_session, settings=get_settings())
    assert len(accessible) == 2


def test_db_unique_schedule_constraints_and_per_slot_status(db_session: Session) -> None:
    """DB enforces uniqueness on CHECKIN and MEDICINE slots while preserving different times."""
    elder = db_session.get(ElderProfile, 1)
    assert elder is not None

    # Legitimate different times for the same medicine succeed and track status independently
    s1 = create_elder_schedule(
        elder,
        ScheduleCreateRequest(
            kind=ScheduleKind.MEDICINE,
            medicine_name="Sleeping Tablets",
            scheduled_time="20:50",
        ),
        db_session,
    )
    s2 = create_elder_schedule(
        elder,
        ScheduleCreateRequest(
            kind=ScheduleKind.MEDICINE,
            medicine_name="Sleeping Tablets",
            scheduled_time="22:10",
        ),
        db_session,
    )
    assert s1.id != s2.id
    assert s1.medicine_id == s2.medicine_id

    # Mark only 20:50 as TAKEN; 22:10 must remain PENDING
    db_session.add(
        MedicineLog(
            elder_id=elder.id,
            medicine_id=s1.medicine_id,
            schedule_id=s1.id,
            scheduled_for=utcnow(),
            status=MedicineStatus.TAKEN,
            responded_at=utcnow(),
        )
    )
    db_session.commit()

    listed = {item.id: item for item in list_elder_schedules(elder, db_session)}
    assert listed[s1.id].today_status == "TAKEN"
    assert listed[s2.id].today_status == "PENDING"

    # Direct DB insert of duplicate CHECKIN (medicine_id=None) fails with IntegrityError
    db_session.add(
        Schedule(
            elder_id=elder.id,
            kind=ScheduleKind.CHECKIN,
            medicine_id=None,
            scheduled_time="14:00",
        )
    )
    db_session.commit()
    db_session.add(
        Schedule(
            elder_id=elder.id,
            kind=ScheduleKind.CHECKIN,
            medicine_id=None,
            scheduled_time="14:00",
        )
    )
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()

    # Direct DB insert of duplicate MEDICINE slot fails with IntegrityError
    db_session.add(
        Schedule(
            elder_id=elder.id,
            kind=ScheduleKind.MEDICINE,
            medicine_id=s1.medicine_id,
            scheduled_time="20:50",
        )
    )
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_unpaired_device_isolation_and_contact_ownership(
    client_no_scheduler: TestClient, db_session: Session
) -> None:
    """Outside Demo Mode, unpaired requests get 401 and paired/adult callers are isolated."""
    prod_settings = Settings(
        _env_file=None,
        app_env="production",
        jwt_secret_key="prod-secret-key-for-phase2-test-32bytes",
    )
    app.dependency_overrides[get_settings] = lambda: prod_settings
    try:
        # Unpaired device cannot see seeded elder or schedules/medicines/contacts
        for path in [
            "/api/elders",
            "/api/elders/1",
            "/api/elders/1/schedules",
            "/api/medicines?elder_id=1",
            "/api/elders/1/contacts",
        ]:
            res = client_no_scheduler.get(path)
            assert res.status_code == 401, f"Expected 401 for {path}, got {res.status_code}"

        # Create Adult A (linked to Elder 2) and Adult B (not linked to Elder 2)
        adult_a = User(
            email="adult-a@example.com",
            hashed_password="hash",
            full_name="Adult A",
            role="family",
            is_active=True,
            is_email_verified=True,
        )
        adult_b = User(
            email="adult-b@example.com",
            hashed_password="hash",
            full_name="Adult B",
            role="family",
            is_active=True,
            is_email_verified=True,
        )
        elder_2 = ElderProfile(
            display_name="Rama Rao",
            language="te",
            pairing_code="PAIR-PHASE2TEST",
        )
        db_session.add_all([adult_a, adult_b, elder_2])
        db_session.flush()
        db_session.add(ElderFamilyLink(user_id=adult_a.id, elder_id=elder_2.id))
        device_1 = ElderDevice(
            elder_id=1,
            device_identifier="dev-phase2-1",
            device_name="Elder 1 Phone",
            session_token_hash="sesshash1",
            refresh_token_hash="hash1",
            is_active=True,
        )
        db_session.add(device_1)
        db_session.commit()

        token_a = create_access_token(
            subject=str(adult_a.id),
            secret_key=prod_settings.jwt_secret_key,
            extra_claims={"role": "family"},
        )
        token_b = create_access_token(
            subject=str(adult_b.id),
            secret_key=prod_settings.jwt_secret_key,
            extra_claims={"role": "family"},
        )
        device_1_token = create_access_token(
            subject=f"device:{device_1.id}",
            secret_key=prod_settings.jwt_secret_key,
            extra_claims={"token_type": "elder_device", "elder_id": 1, "device_id": device_1.id},
        )

        # Adult A can update profile without emergency_contact fields (Setup is single source of truth)
        prof = client_no_scheduler.put(
            "/api/adult/profile",
            headers={"Authorization": f"Bearer {token_a}"},
            json={
                "full_name": "Adult A",
                "phone_number": "+919876543210",
                "preferred_language": "en",
                "relationship_to_elder": "Son",
            },
        )
        assert prof.status_code == 200

        # Adult B cannot access or overwrite Adult A's elder contacts
        forbidden_contacts = client_no_scheduler.get(
            f"/api/elders/{elder_2.id}/contacts",
            headers={"Authorization": f"Bearer {token_b}"},
        )
        assert forbidden_contacts.status_code == 403

        # Paired device for Elder 1 cannot access Elder 2
        cross_device = client_no_scheduler.get(
            f"/api/elders/{elder_2.id}/schedules",
            headers={"Authorization": f"Bearer {device_1_token}"},
        )
        assert cross_device.status_code == 403
    finally:
        app.dependency_overrides.clear()
        get_settings.cache_clear()


def test_migration_deduplicates_schedules_safely(tmp_path: Path) -> None:
    """Verify the SQL deduplication + unique index migration preserves earliest rows & different slots."""
    db_file = tmp_path / "mig_test.db"
    conn = sqlite3.connect(db_file)
    try:
        conn.execute(
            """
            CREATE TABLE schedules (
                id INTEGER PRIMARY KEY,
                elder_id INTEGER NOT NULL,
                kind VARCHAR(32) NOT NULL,
                medicine_id INTEGER,
                scheduled_time VARCHAR(16) NOT NULL,
                timezone VARCHAR(64) NOT NULL,
                enabled BOOLEAN NOT NULL
            )
            """
        )
        # 2 duplicate CHECKIN rows at 14:00, 2 legitimate MEDICINE slots at 20:50 and 22:10
        conn.executemany(
            "INSERT INTO schedules (id, elder_id, kind, medicine_id, scheduled_time, timezone, enabled) VALUES (?, ?, ?, ?, ?, ?, ?)",
            [
                (1, 2, "CHECKIN", None, "14:00", "Asia/Kolkata", 1),
                (2, 2, "CHECKIN", None, "14:00", "Asia/Kolkata", 1),
                (3, 2, "MEDICINE", 5, "20:50", "Asia/Kolkata", 1),
                (4, 2, "MEDICINE", 5, "22:10", "Asia/Kolkata", 1),
            ],
        )
        conn.execute(
            """
            DELETE FROM schedules
            WHERE id NOT IN (
                SELECT MIN(id)
                FROM schedules
                GROUP BY elder_id, kind, COALESCE(medicine_id, -1), scheduled_time
            )
            """
        )
        conn.execute(
            "CREATE UNIQUE INDEX uq_schedules_medicine_slot ON schedules (elder_id, kind, medicine_id, scheduled_time) WHERE medicine_id IS NOT NULL"
        )
        conn.execute(
            "CREATE UNIQUE INDEX uq_schedules_checkin_slot ON schedules (elder_id, kind, scheduled_time) WHERE medicine_id IS NULL"
        )
        rows = conn.execute("SELECT id, kind, scheduled_time FROM schedules ORDER BY id").fetchall()
        assert rows == [(1, "CHECKIN", "14:00"), (3, "MEDICINE", "20:50"), (4, "MEDICINE", "22:10")]
    finally:
        conn.close()
