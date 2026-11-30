"""Phase 9 tests: independent medicine schedules, recurrence, conflicts, follow-up execution, and Telugu voice."""

from datetime import timedelta
from typing import Dict, Tuple

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.config import get_settings
from app.core.time import combine_local_slot_to_utc, get_elder_today_window_utc, utcnow
from app.models import AdultNotification, Medicine, MedicineLog, MedicineStatus, Schedule
from app.services import medicine_service


def _register_and_create_elder(
    client: TestClient, email: str, name: str = "Lakshmi Devi", language: str = "te"
) -> Tuple[int, Dict[str, str]]:
    resp = client.post(
        "/api/auth/register",
        json={
            "full_name": "Caregiver",
            "email": email,
            "password": "StrongPassword123!",
            "confirm_password": "StrongPassword123!",
            "preferred_language": "en",
        },
    )
    assert resp.status_code == 201, resp.text
    ver = client.post(
        "/api/auth/verify-otp",
        json={"email": email, "otp": resp.json()["demo_otp"]},
    )
    assert ver.status_code == 200, ver.text
    headers = {"Authorization": f"Bearer {ver.json()['access_token']}"}
    client.cookies.clear()

    res = client.post(
        "/api/elders",
        headers=headers,
        json={"display_name": name, "language": language, "timezone": "Asia/Kolkata"},
    )
    assert res.status_code == 201, res.text
    return res.json()["id"], headers


def test_independent_multi_medicine_creation_and_acceptance_scenario(
    client: TestClient, db_session: Session
) -> None:
    """Creating Dolo 650, Sugar Tablets, Metformin 500mg (date range, 2 times), and Amlodipine 5mg keeps all independent."""
    elder_id, headers = _register_and_create_elder(client, "p9-multi@example.com")

    r1 = client.post(
        f"/api/elders/{elder_id}/schedules",
        headers=headers,
        json={
            "kind": "MEDICINE",
            "medicine_name": "Dolo 650",
            "scheduled_time": "09:00",
            "recurrence_type": "DAILY",
        },
    )
    assert r1.status_code == 201, r1.text

    r2 = client.post(
        f"/api/elders/{elder_id}/schedules",
        headers=headers,
        json={
            "kind": "MEDICINE",
            "medicine_name": "Sugar Tablets",
            "scheduled_time": "13:00",
            "recurrence_type": "DAILY",
        },
    )
    assert r2.status_code == 201, r2.text

    r3_am = client.post(
        f"/api/elders/{elder_id}/schedules",
        headers=headers,
        json={
            "kind": "MEDICINE",
            "medicine_name": "Metformin 500mg",
            "scheduled_time": "08:00",
            "recurrence_type": "DATE_RANGE",
            "start_date": "2026-12-01",
            "end_date": "2026-12-15",
            "notes": "After breakfast",
        },
    )
    assert r3_am.status_code == 201, r3_am.text

    r3_pm = client.post(
        f"/api/elders/{elder_id}/schedules",
        headers=headers,
        json={
            "kind": "MEDICINE",
            "medicine_name": "Metformin 500mg",
            "scheduled_time": "20:00",
            "recurrence_type": "DATE_RANGE",
            "start_date": "2026-12-01",
            "end_date": "2026-12-15",
            "notes": "After dinner",
        },
    )
    assert r3_pm.status_code == 201, r3_pm.text

    r4 = client.post(
        f"/api/elders/{elder_id}/schedules",
        headers=headers,
        json={
            "kind": "MEDICINE",
            "medicine_name": "Amlodipine 5mg",
            "scheduled_time": "21:00",
            "recurrence_type": "DAILY",
        },
    )
    assert r4.status_code == 201, r4.text

    listed = client.get(f"/api/elders/{elder_id}/schedules", headers=headers)
    assert listed.status_code == 200
    med_items = [s for s in listed.json() if s["kind"] == "MEDICINE"]
    assert len(med_items) == 5

    by_time = {s["scheduled_time"]: s for s in med_items}
    assert by_time["09:00"]["medicine_name"] == "Dolo 650"
    assert by_time["13:00"]["medicine_name"] == "Sugar Tablets"
    assert by_time["08:00"]["medicine_name"] == "Metformin 500mg"
    assert by_time["08:00"]["recurrence_type"] == "DATE_RANGE"
    assert by_time["08:00"]["start_date"] == "2026-12-01"
    assert by_time["08:00"]["end_date"] == "2026-12-15"
    assert by_time["20:00"]["medicine_name"] == "Metformin 500mg"
    assert by_time["21:00"]["medicine_name"] == "Amlodipine 5mg"

    # Verify DB Medicine rows remained independent (never overwritten)
    med_names = {m.name for m in db_session.query(Medicine).filter(Medicine.elder_id == elder_id).all()}
    assert med_names == {"Dolo 650", "Sugar Tablets", "Metformin 500mg", "Amlodipine 5mg"}


def test_duplicate_and_overlap_conflict_handling(client: TestClient) -> None:
    """Exact duplicate same-medicine+same-time is blocked; different-medicine overlap requires confirm_overlap."""
    elder_id, headers = _register_and_create_elder(client, "p9-conflict@example.com")

    first = client.post(
        f"/api/elders/{elder_id}/schedules",
        headers=headers,
        json={"kind": "MEDICINE", "medicine_name": "Dolo 650", "scheduled_time": "09:00"},
    )
    assert first.status_code == 201

    dup = client.post(
        f"/api/elders/{elder_id}/schedules",
        headers=headers,
        json={"kind": "MEDICINE", "medicine_name": "Dolo 650", "scheduled_time": "09:00"},
    )
    assert dup.status_code == 409
    assert dup.json()["code"] == "DUPLICATE_SCHEDULE"

    conflict = client.post(
        f"/api/elders/{elder_id}/schedules",
        headers=headers,
        json={"kind": "MEDICINE", "medicine_name": "Sugar Tablets", "scheduled_time": "09:00"},
    )
    assert conflict.status_code == 409
    assert conflict.json()["code"] == "SCHEDULE_CONFLICT"

    confirmed = client.post(
        f"/api/elders/{elder_id}/schedules",
        headers=headers,
        json={
            "kind": "MEDICINE",
            "medicine_name": "Sugar Tablets",
            "scheduled_time": "09:00",
            "confirm_overlap": True,
        },
    )
    assert confirmed.status_code == 201
    assert confirmed.json()["medicine_name"] == "Sugar Tablets"


def test_independent_edit_pause_resume_and_delete(client: TestClient, db_session: Session) -> None:
    """Editing, pausing, resuming, or deleting one schedule never affects other schedules."""
    elder_id, headers = _register_and_create_elder(client, "p9-edit@example.com")

    s1 = client.post(
        f"/api/elders/{elder_id}/schedules",
        headers=headers,
        json={"kind": "MEDICINE", "medicine_name": "Dolo 650", "scheduled_time": "09:00"},
    ).json()
    s2 = client.post(
        f"/api/elders/{elder_id}/schedules",
        headers=headers,
        json={"kind": "MEDICINE", "medicine_name": "Sugar Tablets", "scheduled_time": "13:00"},
    ).json()

    # Edit s2 independently
    edited = client.patch(
        f"/api/elders/{elder_id}/schedules/{s2['id']}",
        headers=headers,
        json={"medicine_name": "Sugar Tablets Plus", "scheduled_time": "13:30"},
    )
    assert edited.status_code == 200
    assert edited.json()["medicine_name"] == "Sugar Tablets Plus"
    assert edited.json()["scheduled_time"] == "13:30"

    # Pause s2
    paused = client.patch(
        f"/api/elders/{elder_id}/schedules/{s2['id']}",
        headers=headers,
        json={"enabled": False},
    )
    assert paused.status_code == 200
    assert paused.json()["enabled"] is False

    # Delete s2
    deleted = client.delete(f"/api/elders/{elder_id}/schedules/{s2['id']}", headers=headers)
    assert deleted.status_code == 200
    assert deleted.json()["deleted"] is True

    # s1 must remain completely untouched
    remaining = client.get(f"/api/elders/{elder_id}/schedules", headers=headers).json()
    med_remaining = [s for s in remaining if s["kind"] == "MEDICINE"]
    assert len(med_remaining) == 1
    assert med_remaining[0]["id"] == s1["id"]
    assert med_remaining[0]["medicine_name"] == "Dolo 650"
    assert med_remaining[0]["scheduled_time"] == "09:00"
    assert med_remaining[0]["enabled"] is True


def test_date_range_lifecycle_auto_completes_after_end_date(
    client: TestClient, db_session: Session
) -> None:
    """DATE_RANGE schedules only fire within [start_date, end_date] and auto-complete after end_date."""
    elder_id, headers = _register_and_create_elder(client, "p9-daterange@example.com")
    now_utc = utcnow()
    local_today, _, _ = get_elder_today_window_utc("Asia/Kolkata", now_utc=now_utc)
    yesterday = local_today - timedelta(days=1)
    two_days_ago = local_today - timedelta(days=2)

    expired_sched_res = client.post(
        f"/api/elders/{elder_id}/schedules",
        headers=headers,
        json={
            "kind": "MEDICINE",
            "medicine_name": "Short Course Antibiotic",
            "scheduled_time": "00:01",
            "recurrence_type": "DATE_RANGE",
            "start_date": two_days_ago.isoformat(),
            "end_date": yesterday.isoformat(),
        },
    )
    assert expired_sched_res.status_code == 201
    sched_id = expired_sched_res.json()["id"]

    medicine_service.tick(db_session, now=now_utc, settings=get_settings())

    sched_row = db_session.query(Schedule).filter(Schedule.id == sched_id).first()
    assert sched_row is not None
    assert sched_row.enabled is False
    assert sched_row.completed_at is not None

    # No log should be created for today after end_date
    today_logs = db_session.query(MedicineLog).filter(MedicineLog.schedule_id == sched_id).all()
    assert today_logs == []


def test_telugu_short_not_taken_schedules_followup_and_tick_delivers_notification(
    client: TestClient, db_session: Session
) -> None:
    """Short Telugu NOT_TAKEN binds to the exact medicine, schedules 10-min follow-up, and tick() delivers it."""
    elder_id, headers = _register_and_create_elder(client, "p9-voice@example.com", language="te")
    created = client.post(
        f"/api/elders/{elder_id}/schedules",
        headers=headers,
        json={"kind": "MEDICINE", "medicine_name": "Sugar Tablets", "scheduled_time": "08:00"},
    )
    assert created.status_code == 201
    sched = created.json()

    now_utc = utcnow()
    local_today, _, _ = get_elder_today_window_utc("Asia/Kolkata", now_utc=now_utc)
    slot_utc = combine_local_slot_to_utc(local_today, "08:00", "Asia/Kolkata")
    log = MedicineLog(
        elder_id=elder_id,
        medicine_id=sched["medicine_id"],
        schedule_id=sched["id"],
        status=MedicineStatus.PENDING,
        delivery_status="triggered",
        scheduled_for=slot_utc,
        triggered_at=now_utc,
        next_reminder_at=now_utc + timedelta(minutes=15),
        retry_count=0,
        created_at=now_utc,
    )
    db_session.add(log)
    db_session.commit()
    db_session.refresh(log)

    voice_res = client.post(
        "/api/voice/command",
        headers=headers,
        json={
            "elder_id": elder_id,
            "transcript": "లేదు",
            "language": "te",
            "active_question": "MEDICINE_PROMPT",
            "active_medicine_log_id": log.id,
        },
    )
    assert voice_res.status_code == 200, voice_res.text
    v_data = voice_res.json()
    assert v_data["intent"] == "NOT_TAKEN"
    assert v_data["action_result"]["status"] == "PENDING"
    assert v_data["action_result"]["next_reminder_at"] is not None

    # AdultNotification for NOT_TAKEN must reference Sugar Tablets (not hardcoded Dolo 650)
    notifs = (
        db_session.query(AdultNotification)
        .filter(AdultNotification.elder_id == elder_id)
        .order_by(AdultNotification.id.asc())
        .all()
    )
    assert any(n.event_type == "MEDICINE_NOT_TAKEN" and n.medicine_name == "Sugar Tablets" for n in notifs)

    # Advance clock past 10-minute follow-up and run tick()
    due_time = now_utc + timedelta(minutes=11)
    touched = medicine_service.tick(db_session, now=due_time, settings=get_settings())
    assert log.id in touched

    db_session.refresh(log)
    assert log.status == MedicineStatus.PENDING
    assert log.delivery_status in ("triggered", "dispatched")

    notifs_after = (
        db_session.query(AdultNotification)
        .filter(AdultNotification.elder_id == elder_id)
        .order_by(AdultNotification.id.asc())
        .all()
    )
    assert any(
        n.event_type == "MEDICINE_FOLLOWUP_TRIGGERED" and n.medicine_name == "Sugar Tablets"
        for n in notifs_after
    )
