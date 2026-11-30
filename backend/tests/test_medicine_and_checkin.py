"""Tests for Step 7 medicine reminder, daily check-in, and /api/incidents/{id}/respond workflows."""

from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List

from fastapi.testclient import TestClient
import pytest
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.models import (
    CheckinStatus,
    DailyCheckin,
    MedicineLog,
    MedicineStatus,
    NotificationLog,
    Schedule,
    ScheduleKind,
)
from app.services import checkin_service, events, medicine_service


@pytest.fixture()
def client(client_no_scheduler: TestClient) -> TestClient:
    """Use scheduler-disabled TestClient so injected-now medicine/check-in tests are deterministic."""
    return client_no_scheduler


def _capture_events(monkeypatch: pytest.MonkeyPatch) -> List[Dict[str, Any]]:
    published: List[Dict[str, Any]] = []

    def _fake_publish(elder_id: int, event_type: str, payload=None) -> None:
        published.append(
            {"elder_id": elder_id, "type": event_type, "payload": payload or {}}
        )

    monkeypatch.setattr(events, "publish", _fake_publish)
    return published


def test_medicine_taken_and_double_taken_idempotent(
    client: TestClient, db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    """TAKEN sets status & responded_at; repeated TAKEN returns 200 without overwriting responded_at."""
    published = _capture_events(monkeypatch)
    settings = Settings(_env_file=None, medicine_no_response_sec=20)
    due_time = datetime(2026, 11, 29, 3, 0, 0, tzinfo=timezone.utc)  # 08:30 IST (after 08:00 slot)
    monkeypatch.setattr("app.core.time.utcnow", lambda: due_time)
    monkeypatch.setattr("app.services.medicine_service.utcnow", lambda: due_time)

    created_ids = medicine_service.tick(db=db_session, now=due_time, settings=settings)
    assert len(created_ids) == 1
    log_id = created_ids[0]
    assert any(
        p["type"] == "medicine_update" and p["payload"].get("event") == "prompt"
        for p in published
    )

    resp1 = client.post(f"/api/medicines/{log_id}/respond", json={"action": "TAKEN"})
    assert resp1.status_code == 200
    body1 = resp1.json()
    assert body1["status"] == "TAKEN"
    assert body1["responded_at"] is not None
    assert body1["next_reminder_at"] is None

    # Repeated TAKEN is idempotent (same responded_at)
    resp2 = client.post(f"/api/medicines/{log_id}/respond", json={"action": "TAKEN"})
    assert resp2.status_code == 200
    body2 = resp2.json()
    assert body2["status"] == "TAKEN"
    assert body2["responded_at"] == body1["responded_at"]

    meds = client.get("/api/medicines").json()
    assert meds["items"][0]["today_status"] == "TAKEN"


def test_medicine_later_defers_15_min_and_reprompts_at_due_time(
    client: TestClient, db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    """LATER sets next_reminder_at = +15 min, re-prompts when due, and applies no-response rules."""
    published = _capture_events(monkeypatch)
    settings = Settings(
        _env_file=None, medicine_later_min=15, medicine_no_response_sec=20
    )
    t0 = datetime(2026, 11, 29, 3, 0, 0, tzinfo=timezone.utc)
    log_id = medicine_service.tick(db=db_session, now=t0, settings=settings)[0]

    resp_later = client.post(f"/api/medicines/{log_id}/respond", json={"action": "LATER"})
    assert resp_later.status_code == 200
    body = resp_later.json()
    assert body["status"] == "LATER"

    responded_at = datetime.fromisoformat(body["responded_at"].replace("Z", "+00:00"))
    next_rem = datetime.fromisoformat(body["next_reminder_at"].replace("Z", "+00:00"))
    assert abs((next_rem - responded_at) - timedelta(minutes=15)) < timedelta(seconds=1)

    # Tick at +10 min: still LATER (not due yet)
    medicine_service.tick(
        db=db_session, now=responded_at + timedelta(minutes=10), settings=settings
    )
    row = db_session.get(MedicineLog, log_id)
    assert row is not None
    assert row.status == MedicineStatus.LATER

    # Tick at +15 min: transitions back to PENDING and publishes reminder
    reprompt_time = responded_at + timedelta(minutes=15)
    medicine_service.tick(db=db_session, now=reprompt_time, settings=settings)
    db_session.refresh(row)
    assert row.status == MedicineStatus.PENDING
    assert row.retry_count == 0
    assert any(
        p["type"] == "medicine_update"
        and p["payload"].get("event") == "reminder"
        and p["payload"].get("reason") == "LATER_DUE"
        for p in published
    )

    # After MEDICINE_NO_RESPONSE_SEC (20s): retry once, then another 20s -> MISSED_UNCONFIRMED
    medicine_service.tick(
        db=db_session, now=reprompt_time + timedelta(seconds=20), settings=settings
    )
    db_session.refresh(row)
    assert row.status == MedicineStatus.PENDING
    assert row.retry_count == 1

    medicine_service.tick(
        db=db_session, now=reprompt_time + timedelta(seconds=40), settings=settings
    )
    db_session.refresh(row)
    assert row.status == MedicineStatus.MISSED_UNCONFIRMED


def test_medicine_no_response_retry_then_missed_and_closed_409(
    client: TestClient, db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    """No response retries once, marks MISSED_UNCONFIRMED with DEMO_SIMULATED alert, then returns 409."""
    _capture_events(monkeypatch)
    settings = Settings(_env_file=None, medicine_no_response_sec=20)
    t0 = datetime(2026, 11, 29, 3, 0, 0, tzinfo=timezone.utc)

    log_id = medicine_service.tick(db=db_session, now=t0, settings=settings)[0]
    row = db_session.get(MedicineLog, log_id)
    assert row is not None and row.retry_count == 0

    # First no-response timeout (+20s) -> retry_count=1
    medicine_service.tick(db=db_session, now=t0 + timedelta(seconds=20), settings=settings)
    db_session.refresh(row)
    assert row.status == MedicineStatus.PENDING
    assert row.retry_count == 1

    # Second timeout (+40s) -> MISSED_UNCONFIRMED + NotificationLog
    medicine_service.tick(db=db_session, now=t0 + timedelta(seconds=40), settings=settings)
    db_session.refresh(row)
    assert row.status == MedicineStatus.MISSED_UNCONFIRMED
    assert row.next_reminder_at is not None

    notifs = db_session.query(NotificationLog).all()
    assert len(notifs) == 1
    assert notifs[0].channel == "DEMO_SIMULATED"
    assert notifs[0].status == "SIMULATED_SENT"

    # Responding to closed prompt -> 409 PROMPT_CLOSED
    closed_taken = client.post(f"/api/medicines/{log_id}/respond", json={"action": "TAKEN"})
    assert closed_taken.status_code == 409
    assert closed_taken.json()["code"] == "PROMPT_CLOSED"

    closed_later = client.post(f"/api/medicines/{log_id}/respond", json={"action": "LATER"})
    assert closed_later.status_code == 409
    assert closed_later.json()["code"] == "PROMPT_CLOSED"


def test_later_and_no_response_use_independent_settings(
    client: TestClient, db_session: Session
) -> None:
    """Changing MEDICINE_LATER_MIN does not affect MEDICINE_NO_RESPONSE_SEC and vice versa."""
    custom_settings = Settings(
        _env_file=None, medicine_later_min=45, medicine_no_response_sec=7
    )
    t0 = datetime(2026, 11, 29, 3, 0, 0, tzinfo=timezone.utc)
    log_id = medicine_service.tick(
        db=db_session, now=t0, settings=custom_settings
    )[0]
    row = db_session.get(MedicineLog, log_id)
    assert row is not None
    # Initial no-response deadline uses medicine_no_response_sec (7s), unaffected by 45 min
    assert row.next_reminder_at == t0 + timedelta(seconds=7)

    # Switching settings via dependency override and testing LATER uses 45 min
    client.app.dependency_overrides[get_settings] = lambda: custom_settings
    try:
        res = client.post(f"/api/medicines/{log_id}/respond", json={"action": "LATER"})
        assert res.status_code == 200
        body = res.json()
        resp_at = datetime.fromisoformat(body["responded_at"].replace("Z", "+00:00"))
        next_at = datetime.fromisoformat(body["next_reminder_at"].replace("Z", "+00:00"))
        assert abs((next_at - resp_at) - timedelta(minutes=45)) < timedelta(seconds=1)
    finally:
        client.app.dependency_overrides.pop(get_settings, None)


def test_checkin_safe_idempotent_reminders_and_unconfirmed_wording(
    client: TestClient, db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Check-in increments reminder_count up to max, marks UNCONFIRMED with neutral wording, and rejects 409."""
    published = _capture_events(monkeypatch)
    settings = Settings(
        _env_file=None, checkin_retry_sec=20, checkin_max_reminders=2
    )
    # 09:00 IST = 03:30 UTC
    t0 = datetime(2026, 11, 29, 3, 30, 0, tzinfo=timezone.utc)
    monkeypatch.setattr("app.core.time.utcnow", lambda: t0)
    monkeypatch.setattr("app.services.checkin_service.utcnow", lambda: t0)

    created = checkin_service.tick(db=db_session, now=t0, settings=settings)
    assert len(created) == 1
    chk_id = created[0]
    chk = db_session.get(DailyCheckin, chk_id)
    assert chk is not None
    assert chk.status == CheckinStatus.PENDING
    assert chk.reminder_count == 0

    # Reminder 1 at +20s
    checkin_service.tick(db=db_session, now=t0 + timedelta(seconds=20), settings=settings)
    db_session.refresh(chk)
    assert chk.reminder_count == 1
    assert chk.status == CheckinStatus.PENDING

    # Reminder 2 at +40s
    checkin_service.tick(db=db_session, now=t0 + timedelta(seconds=40), settings=settings)
    db_session.refresh(chk)
    assert chk.reminder_count == 2
    assert chk.status == CheckinStatus.PENDING

    # Final miss at +60s -> UNCONFIRMED + neutral family alert
    checkin_service.tick(db=db_session, now=t0 + timedelta(seconds=60), settings=settings)
    db_session.refresh(chk)
    assert chk.status == CheckinStatus.UNCONFIRMED
    assert chk.next_reminder_at is None

    unconfirmed_events = [
        p
        for p in published
        if p["type"] == "checkin_update" and p["payload"].get("event") == "unconfirmed"
    ]
    assert len(unconfirmed_events) == 1
    assert unconfirmed_events[0]["payload"]["message"] == "Safety could not be confirmed"
    assert unconfirmed_events[0]["payload"]["channel"] == "DEMO_SIMULATED"

    status_resp = client.get("/api/checkin/status").json()
    assert status_resp["status"] == "UNCONFIRMED"
    assert status_resp["status_label"] == "Safety could not be confirmed"

    closed_resp = client.post(
        "/api/checkin/respond", json={"elder_id": 1, "action": "SAFE"}
    )
    assert closed_resp.status_code == 409
    assert closed_resp.json()["code"] == "PROMPT_CLOSED"


def test_checkin_safe_and_idempotent_and_no_duplicate_ticks(
    client: TestClient, db_session: Session
) -> None:
    """SAFE confirmation is idempotent and repeated tick() calls create no duplicate logs or check-ins."""
    # Add a second CHECKIN schedule for the same day to confirm one-per-elder-per-day rule
    db_session.add(
        Schedule(
            elder_id=1,
            kind=ScheduleKind.CHECKIN,
            medicine_id=None,
            scheduled_time="09:15",
            timezone="Asia/Kolkata",
            enabled=True,
        )
    )
    db_session.commit()

    settings = Settings(_env_file=None, medicine_no_response_sec=20, checkin_retry_sec=20)
    t0 = datetime(2026, 11, 29, 4, 0, 0, tzinfo=timezone.utc)  # 09:30 IST

    medicine_service.tick(db=db_session, now=t0, settings=settings)
    medicine_service.tick(db=db_session, now=t0 + timedelta(seconds=5), settings=settings)
    assert db_session.query(MedicineLog).count() == 1

    checkin_service.tick(db=db_session, now=t0, settings=settings)
    checkin_service.tick(db=db_session, now=t0 + timedelta(seconds=5), settings=settings)
    assert db_session.query(DailyCheckin).count() == 1

    # Confirm SAFE via API twice -> idempotent
    r1 = client.post("/api/checkin/respond", json={"elder_id": 1, "action": "SAFE"})
    assert r1.status_code == 200
    assert r1.json()["status"] == "SAFE"
    r2 = client.post("/api/checkin/respond", json={"action": "SAFE"})
    assert r2.status_code == 200
    assert r2.json()["responded_at"] == r1.json()["responded_at"]


def test_incident_respond_alias_resolves_explicit_type_and_rejects_ambiguous(
    client: TestClient, db_session: Session
) -> None:
    """POST /api/incidents/{id}/respond routes MEDICINE/CHECKIN explicitly and rejects ambiguous payloads with 422."""
    t0 = datetime(2026, 11, 29, 4, 0, 0, tzinfo=timezone.utc)
    med_log_id = medicine_service.tick(db=db_session, now=t0)[0]
    chk_id = checkin_service.tick(db=db_session, now=t0)[0]

    # Ambiguous: missing type -> 422
    assert (
        client.post(
            f"/api/incidents/{med_log_id}/respond", json={"action": "TAKEN"}
        ).status_code
        == 422
    )
    # Ambiguous: MEDICINE + SAFE -> 422
    assert (
        client.post(
            f"/api/incidents/{med_log_id}/respond",
            json={"type": "MEDICINE", "action": "SAFE"},
        ).status_code
        == 422
    )
    # Ambiguous: CHECKIN + LATER -> 422
    assert (
        client.post(
            f"/api/incidents/{chk_id}/respond",
            json={"type": "CHECKIN", "action": "LATER"},
        ).status_code
        == 422
    )
    # Mismatched elder_id -> 422
    assert (
        client.post(
            f"/api/incidents/{med_log_id}/respond",
            json={"type": "MEDICINE", "action": "TAKEN", "elder_id": 999},
        ).status_code
        == 422
    )

    # Valid MEDICINE resolution
    med_res = client.post(
        f"/api/incidents/{med_log_id}/respond",
        json={"type": "MEDICINE", "action": "TAKEN"},
    )
    assert med_res.status_code == 200
    assert med_res.json()["status"] == "TAKEN"

    # Valid CHECKIN resolution
    chk_res = client.post(
        f"/api/incidents/{chk_id}/respond",
        json={"type": "CHECKIN", "action": "SAFE"},
    )
    assert chk_res.status_code == 200
    assert chk_res.json()["status"] == "SAFE"


def test_forbidden_phrase_absent_from_backend_app_code() -> None:
    """Ensure the misleading emergency-detected wording never appears in backend/app."""
    app_dir = Path(__file__).resolve().parents[1] / "app"
    forbidden = "emergency " + "detected"
    for py_file in app_dir.rglob("*.py"):
        content = py_file.read_text(encoding="utf-8").lower()
        assert forbidden not in content, f"Forbidden wording found in {py_file}"
