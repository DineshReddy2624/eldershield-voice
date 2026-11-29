"""Tests for Step 9 Demo Mode accelerated SOS simulation, safe reset, and mode gating."""

import asyncio
from datetime import timedelta
import threading
import time

from fastapi.testclient import TestClient
import pytest
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.models import (
    AckToken,
    DailyCheckin,
    DemoProfile,
    ElderFamilyLink,
    ElderProfile,
    FamilyContact,
    IncidentEvent,
    IncidentStatus,
    Medicine,
    MedicineLog,
    NotificationLog,
    Schedule,
    SosIncident,
    User,
)
from app.services import demo_service, escalation, events, scheduler


@pytest.fixture()
def client(client_no_scheduler: TestClient) -> TestClient:
    """Use scheduler-disabled TestClient for deterministic demo timing tests."""
    return client_no_scheduler


def test_demo_sos_accelerated_timing_all_3_contacts_and_global_settings_unchanged(
    client: TestClient, db_session: Session
) -> None:
    """POST /api/demo/sos accelerates escalation across 3 contacts without mutating global settings."""
    baseline_settings = get_settings()
    assert baseline_settings.sos_cancel_window_sec == 5
    assert baseline_settings.sos_contact_interval_sec == 15

    # Start accelerated demo SOS with no body
    resp = client.post("/api/demo/sos")
    assert resp.status_code == 200
    body = resp.json()
    assert body["simulated"] is True
    assert body["demo_mode"] is True
    assert body["channel"] == "DEMO_SIMULATED"
    assert body["cancel_window_sec"] == demo_service.DEMO_ACCEL_CANCEL_WINDOW_SEC
    assert body["contact_interval_sec"] == demo_service.DEMO_ACCEL_CONTACT_INTERVAL_SEC
    inc_id = body["incident_id"]
    assert inc_id is not None

    # Duplicate call respects active-incident rule
    dup = client.post("/api/demo/sos", json={"elder_id": 1})
    assert dup.status_code == 200
    assert dup.json()["incident_id"] == inc_id
    assert db_session.query(SosIncident).count() == 1

    # Global settings must remain completely unchanged
    after_settings = get_settings()
    assert after_settings.sos_cancel_window_sec == 5
    assert after_settings.sos_contact_interval_sec == 15

    inc = db_session.get(SosIncident, inc_id)
    assert inc is not None
    t0 = inc.created_at
    assert inc.next_escalation_at == t0 + timedelta(
        seconds=demo_service.DEMO_ACCEL_CANCEL_WINDOW_SEC
    )

    # Escalate 1 -> 2 -> 3 using accelerated 3s interval per contact
    escalation.tick(db=db_session, now=t0 + timedelta(seconds=2), settings=baseline_settings)
    db_session.refresh(inc)
    assert inc.status == IncidentStatus.OPEN
    assert inc.current_level == 1
    assert inc.next_escalation_at == t0 + timedelta(seconds=5)

    escalation.tick(db=db_session, now=t0 + timedelta(seconds=5), settings=baseline_settings)
    db_session.refresh(inc)
    assert inc.current_level == 2
    assert inc.next_escalation_at == t0 + timedelta(seconds=8)

    escalation.tick(db=db_session, now=t0 + timedelta(seconds=8), settings=baseline_settings)
    db_session.refresh(inc)
    assert inc.current_level == 3

    notif_logs = db_session.query(NotificationLog).all()
    assert len(notif_logs) == 3
    assert all(n.channel == "DEMO_SIMULATED" for n in notif_logs)

    ev_rows = (
        db_session.query(IncidentEvent)
        .filter(IncidentEvent.incident_id == inc_id)
        .all()
    )
    assert all("(simulated)" in ev.event for ev in ev_rows)


def test_demo_reset_restores_seeded_state_and_preserves_users(
    client: TestClient, db_session: Session
) -> None:
    """POST /api/demo/reset deletes elder-domain data, reseeds fake baseline, and keeps users intact."""
    # Register an auth user and create a second elder + contacts + SOS
    reg = client.post(
        "/api/auth/register",
        json={
            "full_name": "Ananya Auth",
            "email": "keepme@example.com",
            "password": "StrongPassword123!",
            "confirm_password": "StrongPassword123!",
            "preferred_language": "en",
        },
    )
    assert reg.status_code == 201
    ver = client.post(
        "/api/auth/verify-otp",
        json={"email": "keepme@example.com", "otp": reg.json()["demo_otp"]},
    )
    assert ver.status_code == 200
    headers = {"Authorization": f"Bearer {ver.json()['access_token']}"}

    created_elder = client.post(
        "/api/elders",
        headers=headers,
        json={"display_name": "Extra Elder", "language": "hi", "timezone": "Asia/Kolkata"},
    )
    assert created_elder.status_code == 201

    # Mutate demo elder contact and trigger demo SOS
    client.post(
        "/api/elders/1/contacts",
        json={"name": "Modified Contact", "phone": "+91 00000 99999", "priority": 1},
    )
    assert client.post("/api/demo/sos").status_code == 200
    assert db_session.query(ElderProfile).count() == 2
    assert db_session.query(SosIncident).count() == 1

    # Reset demo environment
    reset_resp = client.post("/api/demo/reset")
    assert reset_resp.status_code == 200
    reset_body = reset_resp.json()
    assert reset_body["reset_completed"] is True
    assert reset_body["demo_mode"] is True

    db_session.expire_all()
    # Users and auth login must remain intact
    assert db_session.query(User).count() == 1
    login_resp = client.post(
        "/api/auth/login",
        json={"email": "keepme@example.com", "password": "StrongPassword123!"},
    )
    assert login_resp.status_code == 200

    # Domain data restored to deterministic seeded state
    assert db_session.query(DemoProfile).count() == 4
    assert db_session.query(ElderProfile).count() == 1
    assert db_session.query(ElderFamilyLink).count() == 0
    assert db_session.query(FamilyContact).count() == 3
    assert db_session.query(Medicine).count() == 2
    assert db_session.query(Schedule).count() == 2
    assert db_session.query(SosIncident).count() == 0
    assert db_session.query(IncidentEvent).count() == 0
    assert db_session.query(AckToken).count() == 0
    assert db_session.query(NotificationLog).count() == 0
    assert db_session.query(MedicineLog).count() == 0
    assert db_session.query(DailyCheckin).count() == 0

    contacts = (
        db_session.query(FamilyContact).order_by(FamilyContact.priority.asc()).all()
    )
    assert contacts[0].name == "Ananya Demo"
    assert contacts[0].phone == "+91 00000 00001"


def test_demo_reset_during_active_incident_drains_sse_and_pauses_ticks(
    client: TestClient, db_session: Session
) -> None:
    """Reset safely clears stale SSE events, keeps queues open, and serializes with scheduler ticks."""
    assert client.post("/api/demo/sos").status_code == 200
    inc = db_session.query(SosIncident).one()
    escalation.tick(
        db=db_session,
        now=inc.created_at + timedelta(seconds=demo_service.DEMO_ACCEL_CANCEL_WINDOW_SEC),
    )

    async def _verify_sse_and_reset() -> None:
        loop = asyncio.get_running_loop()
        events.set_event_loop(loop)
        q = events.subscribe(1)
        try:
            events.publish(1, "sos_update", {"stale": True})
            await asyncio.sleep(0.02)
            assert q.qsize() == 1

            # Verify pause_ticks blocks concurrent run_once during reset
            tick_entered = threading.Event()
            with scheduler.pause_ticks():
                def _try_tick() -> None:
                    scheduler.run_once(Settings(_env_file=None))
                    tick_entered.set()

                t = threading.Thread(target=_try_tick)
                t.start()
                time.sleep(0.05)
                assert not tick_entered.is_set()

            t.join(timeout=2.0)
            assert tick_entered.is_set()

            # Reset via thread (as FastAPI sync endpoint does) while SSE queue is subscribed
            reset_resp = await asyncio.to_thread(client.post, "/api/demo/reset")
            assert reset_resp.status_code == 200

            # Stale event drained; queue stays open to receive fresh post-reset events
            assert q.empty()
            assert events.subscriber_count(1) == 1
            events.publish(1, "checkin_update", {"fresh_after_reset": True})
            await asyncio.sleep(0.02)
            fresh = q.get_nowait()
            assert fresh["payload"]["fresh_after_reset"] is True
        finally:
            events.unsubscribe(1, q)
            events.clear_event_loop()

    asyncio.run(_verify_sse_and_reset())


def test_demo_routes_return_404_outside_demo_mode(client: TestClient) -> None:
    """POST /api/demo/sos and /api/demo/reset return 404 when APP_ENV != demo."""
    prod_settings = Settings(_env_file=None, app_env="production")
    client.app.dependency_overrides[get_settings] = lambda: prod_settings
    try:
        sos_resp = client.post("/api/demo/sos")
        assert sos_resp.status_code == 404
        assert sos_resp.json()["code"] == "DEMO_MODE_DISABLED"

        reset_resp = client.post("/api/demo/reset")
        assert reset_resp.status_code == 404
        assert reset_resp.json()["code"] == "DEMO_MODE_DISABLED"
    finally:
        client.app.dependency_overrides.pop(get_settings, None)
