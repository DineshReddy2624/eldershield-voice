"""Tests for Step 4 CRUD endpoints, elder authorization, timezone queries, and restart persistence."""

from datetime import datetime, timezone
from pathlib import Path
from typing import Dict

from fastapi.testclient import TestClient
import pytest
from sqlalchemy.orm import Session, sessionmaker

import app.database.session as session_module
from app.config import Settings, get_settings
from app.database.session import _build_sqlite_engine, get_db, init_db
from app.main import create_application
from app.models import (
    CheckinStatus,
    DailyCheckin,
    ElderProfile,
    Medicine,
    MedicineLog,
    MedicineStatus,
    Schedule,
    ScheduleKind,
)
from app.seed import DEMO_PAIRING_CODE
from app.services.checkin_service import get_today_checkin_status
from app.services.medicine_service import list_medicines_with_today_status


@pytest.fixture()
def client(client_no_scheduler: TestClient) -> TestClient:
    """Use scheduler-disabled TestClient so injected-now timezone tests are deterministic."""
    return client_no_scheduler


def _register_and_get_headers(client: TestClient, email: str, name: str = "Caregiver") -> Dict[str, str]:
    resp = client.post(
        "/api/auth/register",
        json={
            "full_name": name,
            "email": email,
            "password": "StrongPassword123!",
            "confirm_password": "StrongPassword123!",
            "preferred_language": "en",
        },
    )
    assert resp.status_code == 201
    ver = client.post(
        "/api/auth/verify-otp",
        json={"email": email, "otp": resp.json()["demo_otp"]},
    )
    assert ver.status_code == 200
    token = ver.json()["access_token"]
    client.cookies.clear()
    return {"Authorization": f"Bearer {token}"}


def test_contacts_upsert_and_validation_failures(client: TestClient) -> None:
    """Upsert contacts by priority 1-3, reject priority 4, 4th contact batch, and unknown elder."""
    # Upsert priority 1 on demo elder (no login in demo mode)
    resp = client.post(
        "/api/elders/1/contacts",
        json={
            "name": "Updated Primary Contact",
            "phone": "+91 00000 00011",
            "priority": 1,
            "preferred_language": "te",
            "enabled": True,
        },
    )
    assert resp.status_code == 200
    contacts = resp.json()
    assert len(contacts) == 3
    assert contacts[0]["priority"] == 1
    assert contacts[0]["name"] == "Updated Primary Contact"

    # GET contacts verifies priority order
    get_resp = client.get("/api/elders/1/contacts")
    assert get_resp.status_code == 200
    assert [c["priority"] for c in get_resp.json()] == [1, 2, 3]

    # Priority 4 rejected
    bad_prio = client.post(
        "/api/elders/1/contacts",
        json={"name": "Too Low", "phone": "+91 00000 00004", "priority": 4},
    )
    assert bad_prio.status_code == 422

    # 4th contact in batch rejected
    fourth_batch = client.post(
        "/api/elders/1/contacts",
        json={
            "contacts": [
                {"name": "C1", "phone": "+91 00000 00001", "priority": 1},
                {"name": "C2", "phone": "+91 00000 00002", "priority": 2},
                {"name": "C3", "phone": "+91 00000 00003", "priority": 3},
                {"name": "C4", "phone": "+91 00000 00004", "priority": 3},
            ]
        },
    )
    assert fourth_batch.status_code == 422

    # Duplicate priority in batch rejected
    dup_batch = client.post(
        "/api/elders/1/contacts",
        json={
            "contacts": [
                {"name": "C1", "phone": "+91 00000 00001", "priority": 1},
                {"name": "C2", "phone": "+91 00000 00002", "priority": 1},
            ]
        },
    )
    assert dup_batch.status_code == 400
    assert dup_batch.json()["code"] == "DUPLICATE_PRIORITY"

    # Unknown elder -> 404
    unknown = client.post(
        "/api/elders/99999/contacts",
        json={"name": "Ghost", "phone": "+91 00000 00001", "priority": 1},
    )
    assert unknown.status_code == 404
    assert unknown.json()["code"] == "ELDER_NOT_FOUND"


def test_schedules_crud_and_cross_elder_medicine_rejection(
    client: TestClient, db_session: Session
) -> None:
    """Create valid schedules and reject invalid timezone, HH:MM, or another elder's medicine."""
    # Read seeded schedules
    list_resp = client.get("/api/elders/1/schedules")
    assert list_resp.status_code == 200
    assert len(list_resp.json()) == 2

    # Create a new valid CHECKIN schedule on demo elder
    create_chk = client.post(
        "/api/elders/1/schedules",
        json={
            "kind": "CHECKIN",
            "scheduled_time": "20:00",
            "timezone": "Asia/Kolkata",
            "enabled": True,
        },
    )
    assert create_chk.status_code == 201
    assert create_chk.json()["kind"] == "CHECKIN"
    assert create_chk.json()["scheduled_time"] == "20:00"

    # Invalid timezone rejected (zoneinfo)
    bad_tz = client.post(
        "/api/elders/1/schedules",
        json={
            "kind": "CHECKIN",
            "scheduled_time": "10:00",
            "timezone": "Mars/Olympus",
        },
    )
    assert bad_tz.status_code == 422

    # Invalid HH:MM rejected
    bad_time = client.post(
        "/api/elders/1/schedules",
        json={
            "kind": "CHECKIN",
            "scheduled_time": "9:00",
            "timezone": "Asia/Kolkata",
        },
    )
    assert bad_time.status_code == 422

    # Create second elder and a medicine belonging to second elder
    headers_a = _register_and_get_headers(client, "ownera@example.com")
    elder2_resp = client.post(
        "/api/elders",
        headers=headers_a,
        json={"display_name": "Ramesh Kumar", "language": "hi", "timezone": "Asia/Kolkata"},
    )
    assert elder2_resp.status_code == 201
    elder2_id = elder2_resp.json()["id"]

    other_med = Medicine(elder_id=elder2_id, name="Other Elder Med", dosage_label="10 mg")
    db_session.add(other_med)
    db_session.commit()
    db_session.refresh(other_med)

    # Attempting to schedule elder 2's medicine under elder 1 must be rejected
    cross_resp = client.post(
        "/api/elders/1/schedules",
        json={
            "kind": "MEDICINE",
            "medicine_id": other_med.id,
            "scheduled_time": "12:00",
            "timezone": "Asia/Kolkata",
        },
    )
    assert cross_resp.status_code == 400
    assert cross_resp.json()["code"] == "MEDICINE_ELDER_MISMATCH"


def test_pairing_one_time_consumption_and_failures(client: TestClient) -> None:
    """POST /api/pair consumes one-time code, rejects reuse with 409, and unknown with 404."""
    ok_resp = client.post("/api/pair", json={"pairing_code": DEMO_PAIRING_CODE})
    assert ok_resp.status_code == 200
    body = ok_resp.json()
    assert body["elder_id"] == 1
    assert body["display_name"] == "Lakshmi Devi"
    assert body["paired_at"].endswith("Z") or body["paired_at"].endswith("+00:00")

    # Reuse -> 409 PAIRING_CODE_USED
    reused_resp = client.post("/api/pair", json={"pairing_code": DEMO_PAIRING_CODE})
    assert reused_resp.status_code == 409
    assert reused_resp.json()["code"] == "PAIRING_CODE_USED"

    # Unknown -> 404 PAIRING_CODE_INVALID
    invalid_resp = client.post("/api/pair", json={"pairing_code": "NO-SUCH-CODE"})
    assert invalid_resp.status_code == 404
    assert invalid_resp.json()["code"] == "PAIRING_CODE_INVALID"


def test_medicines_and_checkin_status_with_elder_timezone_today(
    client: TestClient, db_session: Session
) -> None:
    """GET /api/medicines and /api/checkin/status compute 'today' in elder timezone and return all statuses."""
    med_resp = client.get("/api/medicines")
    assert med_resp.status_code == 200
    med_data = med_resp.json()
    assert med_data["elder_id"] == 1
    assert len(med_data["items"]) == 2
    assert med_data["items"][0]["today_status"] == "PENDING"
    assert med_data["items"][1]["today_status"] is None

    chk_resp = client.get("/api/checkin/status")
    assert chk_resp.status_code == 200
    assert chk_resp.json()["status"] == "PENDING"

    # Verify IST midnight boundary: 2026-11-29 20:00Z is 2026-11-30 01:30 IST
    elder = db_session.get(ElderProfile, 1)
    assert elder is not None
    med1 = db_session.query(Medicine).filter(Medicine.elder_id == 1).order_by(Medicine.id.asc()).first()
    sched1 = (
        db_session.query(Schedule)
        .filter(Schedule.elder_id == 1, Schedule.kind == ScheduleKind.MEDICINE)
        .first()
    )
    assert med1 is not None and sched1 is not None

    nov29_ist_slot = datetime(2026, 11, 29, 2, 30, tzinfo=timezone.utc)  # 08:00 IST Nov 29
    nov30_ist_slot = datetime(2026, 11, 29, 20, 30, tzinfo=timezone.utc)  # 02:00 IST Nov 30
    db_session.add_all(
        [
            MedicineLog(
                elder_id=1,
                medicine_id=med1.id,
                schedule_id=sched1.id,
                status=MedicineStatus.TAKEN,
                scheduled_for=nov29_ist_slot,
            ),
            MedicineLog(
                elder_id=1,
                medicine_id=med1.id,
                schedule_id=sched1.id,
                status=MedicineStatus.LATER,
                scheduled_for=nov30_ist_slot,
            ),
            DailyCheckin(
                elder_id=1,
                scheduled_for=nov30_ist_slot,
                status=CheckinStatus.UNCONFIRMED,
            ),
        ]
    )
    db_session.commit()

    utc_evening = datetime(2026, 11, 29, 20, 0, tzinfo=timezone.utc)
    meds_at_ist_nov30 = list_medicines_with_today_status(elder, db_session, now_utc=utc_evening)
    assert meds_at_ist_nov30.items[0].today_status == MedicineStatus.LATER

    chk_at_ist_nov30 = get_today_checkin_status(elder, db_session, now_utc=utc_evening)
    assert chk_at_ist_nov30.status == "UNCONFIRMED"
    assert chk_at_ist_nov30.status_label == "Safety could not be confirmed"

    # Elder without any CHECKIN schedule -> NOT_SCHEDULED
    headers = _register_and_get_headers(client, "nosched@example.com")
    new_elder = client.post(
        "/api/elders",
        headers=headers,
        json={"display_name": "Meenakshi", "language": "ta", "timezone": "Asia/Kolkata"},
    ).json()
    chk_none = client.get(f"/api/checkin/status?elder_id={new_elder['id']}", headers=headers)
    assert chk_none.status_code == 200
    assert chk_none.json()["status"] == "NOT_SCHEDULED"


def test_authorization_rules_demo_vs_authenticated_vs_production(
    client: TestClient,
) -> None:
    """Enforce Demo elder access without login, 403 for unlinked JWT, and 401 outside demo mode."""
    user_a_headers = _register_and_get_headers(client, "usera@example.com", "User A")
    user_b_headers = _register_and_get_headers(client, "userb@example.com", "User B")

    # User A creates an elder -> automatically linked
    create_resp = client.post(
        "/api/elders",
        headers=user_a_headers,
        json={"display_name": "Elder Of A", "language": "hi", "timezone": "Asia/Kolkata"},
    )
    assert create_resp.status_code == 201
    elder_a_id = create_resp.json()["id"]

    # Linked user A can read/write their elder
    assert client.get("/api/elders", headers=user_a_headers).status_code == 200
    assert [e["id"] for e in client.get("/api/elders", headers=user_a_headers).json()] == [elder_a_id]
    assert (
        client.post(
            f"/api/elders/{elder_a_id}/contacts",
            headers=user_a_headers,
            json={"name": "Caregiver A", "phone": "+91 00000 11111", "priority": 1},
        ).status_code
        == 200
    )

    # Unlinked user B gets 403 FORBIDDEN_ELDER on Elder A and Demo Elder
    for target_id in (elder_a_id, 1):
        res = client.get(f"/api/elders/{target_id}/schedules", headers=user_b_headers)
        assert res.status_code == 403
        assert res.json()["code"] == "FORBIDDEN_ELDER"

    # Demo mode with NO login: Demo elder (1) allowed, non-demo elder (elder_a_id) rejected (401)
    assert client.get("/api/elders/1/schedules").status_code == 200
    assert client.get(f"/api/elders/{elder_a_id}/schedules").status_code == 401
    assert client.post(
        "/api/elders",
        json={"display_name": "Unauth Elder", "language": "en", "timezone": "Asia/Kolkata"},
    ).status_code == 401

    # Outside demo mode (APP_ENV=production) with no JWT: 401 even on Demo elder
    prod_settings = Settings(_env_file=None, app_env="production")
    client.app.dependency_overrides[get_settings] = lambda: prod_settings
    try:
        assert client.get("/api/elders").status_code == 401
        assert client.get("/api/elders/1/schedules").status_code == 401
        assert client.get("/api/medicines").status_code == 401
        assert client.get("/api/checkin/status").status_code == 401
        # Valid linked JWT still works in production mode
        assert client.get(f"/api/elders/{elder_a_id}/schedules", headers=user_a_headers).status_code == 200
    finally:
        client.app.dependency_overrides.pop(get_settings, None)


def test_crud_data_persists_across_app_and_session_rebuild(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Created elder, contacts, schedules, and pairing state persist across app/DB restart."""
    persist_db = tmp_path / "persistent.db"

    def _run_boot_cycle():
        eng = _build_sqlite_engine(str(persist_db))
        Sess = sessionmaker(autocommit=False, autoflush=False, bind=eng, future=True)
        monkeypatch.setattr(session_module, "engine", eng)
        monkeypatch.setattr(session_module, "SessionLocal", Sess)
        monkeypatch.setattr(session_module, "ACTIVE_DATABASE_MODE", "sqlite")
        new_app = create_application()

        def _override_db():
            db = Sess()
            try:
                yield db
            finally:
                db.close()

        new_app.dependency_overrides[get_db] = _override_db
        return new_app, eng

    # First process lifetime: write CRUD records
    app1, eng1 = _run_boot_cycle()
    with TestClient(app1) as c1:
        headers = _register_and_get_headers(c1, "persist@example.com", "Persist Family")
        created = c1.post(
            "/api/elders",
            headers=headers,
            json={"display_name": "Persisted Elder", "language": "ta", "timezone": "Asia/Kolkata"},
        )
        assert created.status_code == 201
        elder_id = created.json()["id"]
        pairing_code = created.json()["pairing_code"]

        c1.post(
            f"/api/elders/{elder_id}/contacts",
            headers=headers,
            json={"name": "Saved Contact", "phone": "+91 00000 22222", "priority": 1},
        )
        c1.post(
            f"/api/elders/{elder_id}/schedules",
            headers=headers,
            json={"kind": "CHECKIN", "scheduled_time": "10:30", "timezone": "Asia/Kolkata"},
        )
        assert c1.post("/api/pair", json={"pairing_code": pairing_code}).status_code == 200
    app1.dependency_overrides.clear()
    eng1.dispose()

    # Second process lifetime: rebuild engine, session factory, and FastAPI app
    app2, eng2 = _run_boot_cycle()
    try:
        with TestClient(app2) as c2:
            login = c2.post(
                "/api/auth/login",
                json={"email": "persist@example.com", "password": "StrongPassword123!"},
            )
            assert login.status_code == 200
            headers2 = {"Authorization": f"Bearer {login.json()['access_token']}"}

            elders = c2.get("/api/elders", headers=headers2).json()
            assert len(elders) == 1
            assert elders[0]["display_name"] == "Persisted Elder"
            assert elders[0]["pairing_used_at"] is not None

            contacts = c2.get(f"/api/elders/{elder_id}/contacts", headers=headers2).json()
            assert len(contacts) == 1
            assert contacts[0]["name"] == "Saved Contact"

            schedules = c2.get(f"/api/elders/{elder_id}/schedules", headers=headers2).json()
            assert len(schedules) == 1
            assert schedules[0]["scheduled_time"] == "10:30"

            assert c2.post("/api/pair", json={"pairing_code": pairing_code}).status_code == 409
    finally:
        app2.dependency_overrides.clear()
        eng2.dispose()
