"""Tests for Step 5 SOS escalation engine, simulated notifications, ack tokens, and endpoints."""

from datetime import datetime, timedelta, timezone
import hashlib
import logging
from typing import Any, Dict, List

from fastapi.testclient import TestClient
import pytest
from sqlalchemy.orm import Session

from app.config import Settings
from app.core.exceptions import register_exception_handlers
from app.models import (
    AckToken,
    ElderProfile,
    FamilyContact,
    IncidentEvent,
    IncidentStatus,
    NotificationLog,
    SosIncident,
)
from app.services import escalation, events, tokens
from app.services.notification import DemoNotificationAdapter, NotificationAdapter


@pytest.fixture()
def client(client_no_scheduler: TestClient) -> TestClient:
    """Use scheduler-disabled TestClient so injected-now SOS tests are deterministic."""
    return client_no_scheduler


def _capture_events(monkeypatch: pytest.MonkeyPatch) -> List[Dict[str, Any]]:
    published: List[Dict[str, Any]] = []

    def _fake_publish(elder_id: int, event_type: str, payload=None) -> None:
        published.append(
            {"elder_id": elder_id, "type": event_type, "payload": payload or {}}
        )

    monkeypatch.setattr(events, "publish", _fake_publish)
    return published


def test_trigger_and_duplicate_trigger_returns_same_incident(
    client: TestClient, db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    """POST /api/sos/trigger creates PENDING_CANCEL once and returns same incident on duplicate trigger."""
    published = _capture_events(monkeypatch)

    resp1 = client.post("/api/sos/trigger", json={"elder_id": 1, "source": "button"})
    assert resp1.status_code == 201
    inc1 = resp1.json()
    assert inc1["status"] == "PENDING_CANCEL"
    assert inc1["current_level"] == 0
    assert inc1["next_escalation_at"] is not None
    assert len(inc1["events"]) == 1
    assert any(p["type"] == "sos_update" for p in published)
    assert any(p["type"] == "incident_event" for p in published)

    # Duplicate trigger returns same incident with no duplicate DB row or event
    resp2 = client.post("/api/sos/trigger", json={"elder_id": 1, "source": "voice"})
    assert resp2.status_code == 201
    inc2 = resp2.json()
    assert inc2["id"] == inc1["id"]
    assert db_session.query(SosIncident).count() == 1
    assert len(inc2["events"]) == 1


def test_cancel_in_and_out_of_window(
    client: TestClient, db_session: Session
) -> None:
    """SOS can be cancelled during PENDING_CANCEL before deadline, and fails with 409 afterward."""
    settings = Settings(_env_file=None, sos_cancel_window_sec=5)
    t0 = datetime(2026, 11, 29, 10, 0, 0, tzinfo=timezone.utc)
    elder = db_session.get(ElderProfile, 1)
    assert elder is not None

    # Cancel in window via HTTP
    inc_resp = client.post("/api/sos/trigger", json={"elder_id": 1, "source": "button"})
    inc_id = inc_resp.json()["id"]
    cancel_resp = client.post(f"/api/sos/{inc_id}/cancel", json={"reason": "False alarm"})
    assert cancel_resp.status_code == 200
    assert cancel_resp.json()["status"] == "CANCELLED"
    assert cancel_resp.json()["next_escalation_at"] is None

    # Re-cancelling already-cancelled incident -> 409 SOS_NOT_CANCELLABLE
    again = client.post(f"/api/sos/{inc_id}/cancel")
    assert again.status_code == 409
    assert again.json()["code"] == "SOS_NOT_CANCELLABLE"

    # Trigger again with explicit t0 and test expiry at t0 + 5s (outside window)
    inc2 = escalation.trigger_sos(
        db=db_session, elder=elder, source="button", settings=settings, now=t0
    )
    with pytest.raises(Exception) as exc_info:
        escalation.cancel_sos(
            db=db_session,
            incident_id=inc2.id,
            user=None,
            settings=settings,
            now=t0 + timedelta(seconds=5),
        )
    assert getattr(exc_info.value, "code", None) == "SOS_NOT_CANCELLABLE"

    # Escalate to OPEN via tick() then HTTP cancel must return 409
    escalation.tick(db=db_session, now=t0 + timedelta(seconds=5), settings=settings)
    open_cancel = client.post(f"/api/sos/{inc2.id}/cancel")
    assert open_cancel.status_code == 409
    assert open_cancel.json()["code"] == "SOS_NOT_CANCELLABLE"


def test_full_escalation_1_to_2_to_3_to_failed_and_wording(
    client: TestClient, db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Full SOS progression 1 -> 2 -> 3 -> FAILED with simulated logs and safe Call 112 wording."""
    published = _capture_events(monkeypatch)
    settings = Settings(
        _env_file=None, sos_cancel_window_sec=5, sos_contact_interval_sec=15
    )
    elder = db_session.get(ElderProfile, 1)
    assert elder is not None
    t0 = datetime(2026, 11, 29, 10, 0, 0, tzinfo=timezone.utc)

    inc = escalation.trigger_sos(
        db=db_session, elder=elder, source="button", settings=settings, now=t0
    )
    assert inc.status == IncidentStatus.PENDING_CANCEL

    # Active SOS returns this incident
    active_resp = client.get("/api/sos/active")
    assert active_resp.status_code == 200
    assert active_resp.json()["id"] == inc.id

    # Level 1 at t0 + 5s
    escalation.tick(db=db_session, now=t0 + timedelta(seconds=5), settings=settings)
    # Level 2 at t0 + 20s
    escalation.tick(db=db_session, now=t0 + timedelta(seconds=20), settings=settings)
    # Level 3 at t0 + 35s
    escalation.tick(db=db_session, now=t0 + timedelta(seconds=35), settings=settings)

    row = db_session.get(SosIncident, inc.id)
    assert row is not None
    assert row.status == IncidentStatus.OPEN
    assert row.current_level == 3

    # Level 3 expires at t0 + 50s -> FAILED + CALL_112_SUGGESTED
    escalation.tick(db=db_session, now=t0 + timedelta(seconds=50), settings=settings)
    db_session.refresh(row)
    assert row.status == IncidentStatus.FAILED
    assert row.next_escalation_at is None

    # No active SOS once FAILED
    assert client.get("/api/sos/active").json() is None

    # History endpoint includes full timeline and call_112_available=True
    history_resp = client.get("/api/elders/1/incidents")
    assert history_resp.status_code == 200
    history = history_resp.json()
    assert len(history) == 1
    item = history[0]
    assert item["status"] == "FAILED"
    assert item["call_112_available"] is True
    assert item["response_time_sec"] is None
    event_names = [e["event"] for e in item["events"]]
    assert "CONTACT_1_ALERTED (simulated)" in event_names
    assert "CONTACT_2_ALERTED (simulated)" in event_names
    assert "CONTACT_3_ALERTED (simulated)" in event_names
    assert "CALL_112_SUGGESTED" in event_names

    # Verify NotificationLog uses DEMO_SIMULATED and SIMULATED_SENT
    notif_logs = db_session.query(NotificationLog).all()
    assert len(notif_logs) == 3
    assert all(n.channel == "DEMO_SIMULATED" for n in notif_logs)
    assert all(n.status == "SIMULATED_SENT" for n in notif_logs)

    # Confirm no misleading wording anywhere in events or published payloads
    serialized = str(history) + str(published)
    assert "emergency services contacted" not in serialized.lower()
    assert "112 contacted" not in serialized.lower()


@pytest.mark.parametrize("ack_level", [1, 2, 3])
def test_ack_at_each_level_stops_all_further_events(
    ack_level: int,
    client: TestClient,
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Acknowledging at level 1, 2, or 3 stops escalation immediately and computes response_time_sec."""
    published = _capture_events(monkeypatch)
    settings = Settings(
        _env_file=None, sos_cancel_window_sec=5, sos_contact_interval_sec=15
    )
    elder = db_session.get(ElderProfile, 1)
    assert elder is not None
    t0 = datetime(2026, 11, 29, 10, 0, 0, tzinfo=timezone.utc)

    inc = escalation.trigger_sos(
        db=db_session, elder=elder, source="button", settings=settings, now=t0
    )

    step_time = t0 + timedelta(seconds=5)
    for _ in range(ack_level):
        escalation.tick(db=db_session, now=step_time, settings=settings)
        step_time += timedelta(seconds=15)

    # Capture latest ack token link from simulated notification event
    notif_events = [
        p
        for p in published
        if p["type"] == "incident_event" and "ack_link" in p["payload"]
    ]
    assert len(notif_events) == ack_level
    raw_token = notif_events[-1]["payload"]["ack_link"].split("/ack/")[-1]

    if ack_level == 2:
        # Test dashboard acknowledgement on level 2
        ack_resp = client.post(
            f"/api/sos/{inc.id}/acknowledge",
            json={"acknowledged_by": "Kiran Demo"},
        )
        assert ack_resp.status_code == 200
        assert ack_resp.json()["status"] == "ACKNOWLEDGED"
        assert ack_resp.json()["acknowledged_by"] == "Kiran Demo"
        assert ack_resp.json()["response_time_sec"] is not None
    else:
        # Test token acknowledgement on level 1 and level 3
        ack_resp = client.get(f"/api/ack/{raw_token}")
        assert ack_resp.status_code == 200
        summary = ack_resp.json()
        assert set(summary.keys()) == {
            "incident_id",
            "status",
            "elder_first_name",
            "level",
            "created_at",
        }
        assert summary["status"] == "ACKNOWLEDGED"
        assert summary["elder_first_name"] == "Lakshmi"
        assert summary["level"] == ack_level
        assert "phone" not in str(summary).lower()

    events_count_at_ack = (
        db_session.query(IncidentEvent)
        .filter(IncidentEvent.incident_id == inc.id)
        .count()
    )

    # Further ticks far into the future must NOT produce any new events
    processed = escalation.tick(
        db=db_session, now=t0 + timedelta(minutes=30), settings=settings
    )
    assert processed == []
    assert (
        db_session.query(IncidentEvent)
        .filter(IncidentEvent.incident_id == inc.id)
        .count()
        == events_count_at_ack
    )


def test_two_ticks_on_one_incident_escalate_once_and_overdue_advances_one_level(
    db_session: Session,
) -> None:
    """Two tick() calls produce one escalation, and an overdue incident advances one level per tick."""
    settings = Settings(
        _env_file=None, sos_cancel_window_sec=5, sos_contact_interval_sec=15
    )
    elder = db_session.get(ElderProfile, 1)
    assert elder is not None
    t0 = datetime(2026, 11, 29, 10, 0, 0, tzinfo=timezone.utc)

    inc = escalation.trigger_sos(
        db=db_session, elder=elder, source="button", settings=settings, now=t0
    )

    # Overdue by 5+ intervals (t0 + 100s): first tick advances ONLY to level 1
    overdue_now = t0 + timedelta(seconds=100)
    first = escalation.tick(db=db_session, now=overdue_now, settings=settings)
    assert first == [inc.id]

    row = db_session.get(SosIncident, inc.id)
    assert row is not None
    assert row.current_level == 1
    assert row.status == IncidentStatus.OPEN

    # Immediate second tick at the same timestamp must do nothing
    second = escalation.tick(db=db_session, now=overdue_now, settings=settings)
    assert second == []
    db_session.refresh(row)
    assert row.current_level == 1
    assert db_session.query(NotificationLog).count() == 1


def test_missing_or_disabled_contact_is_skipped(db_session: Session) -> None:
    """Disabled or missing priority contact logs SKIPPED and advances to the next enabled contact."""
    settings = Settings(
        _env_file=None, sos_cancel_window_sec=5, sos_contact_interval_sec=15
    )
    elder = db_session.get(ElderProfile, 1)
    assert elder is not None

    # Disable priority 1 and delete priority 2 so level 1 & 2 skip straight to priority 3
    c1 = (
        db_session.query(FamilyContact)
        .filter(FamilyContact.elder_id == 1, FamilyContact.priority == 1)
        .one()
    )
    c2 = (
        db_session.query(FamilyContact)
        .filter(FamilyContact.elder_id == 1, FamilyContact.priority == 2)
        .one()
    )
    c1.enabled = False
    db_session.delete(c2)
    db_session.commit()

    t0 = datetime(2026, 11, 29, 10, 0, 0, tzinfo=timezone.utc)
    inc = escalation.trigger_sos(
        db=db_session, elder=elder, source="button", settings=settings, now=t0
    )

    escalation.tick(db=db_session, now=t0 + timedelta(seconds=5), settings=settings)
    row = db_session.get(SosIncident, inc.id)
    assert row is not None
    assert row.current_level == 3
    assert row.status == IncidentStatus.OPEN

    ev_rows = (
        db_session.query(IncidentEvent)
        .filter(IncidentEvent.incident_id == inc.id)
        .order_by(IncidentEvent.id.asc())
        .all()
    )
    statuses = [(ev.level, ev.delivery_status) for ev in ev_rows]
    assert (1, "SKIPPED") in statuses
    assert (2, "SKIPPED") in statuses
    assert (3, "SIMULATED_SENT") in statuses


def test_ack_tokens_hash_storage_expiry_reuse_unknown_and_log_redaction(
    client: TestClient,
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """DB stores SHA-256 hash not raw token; expired/reused/unknown fail cleanly; 500 redacts /api/ack/."""
    published = _capture_events(monkeypatch)
    settings = Settings(
        _env_file=None,
        sos_cancel_window_sec=5,
        sos_contact_interval_sec=15,
        ack_token_ttl_min=60,
    )
    elder = db_session.get(ElderProfile, 1)
    assert elder is not None
    t0 = datetime(2026, 11, 29, 10, 0, 0, tzinfo=timezone.utc)

    inc = escalation.trigger_sos(
        db=db_session, elder=elder, source="button", settings=settings, now=t0
    )
    escalation.tick(db=db_session, now=t0 + timedelta(seconds=5), settings=settings)

    raw_token = [
        p["payload"]["ack_link"]
        for p in published
        if p["type"] == "incident_event" and "ack_link" in p["payload"]
    ][-1].split("/ack/")[-1]
    expected_hash = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()

    token_row = db_session.query(AckToken).one()
    assert token_row.token_hash == expected_hash
    assert token_row.token_hash != raw_token

    # Raw token must NOT appear in any persisted DB table
    for ev in db_session.query(IncidentEvent).all():
        assert raw_token not in ev.event
    for nl in db_session.query(NotificationLog).all():
        assert raw_token not in (nl.provider_reference or "")

    # Unknown token -> 404 TOKEN_INVALID
    bad_resp = client.get("/api/ack/unknown-random-token-value")
    assert bad_resp.status_code == 404
    assert bad_resp.json()["code"] == "TOKEN_INVALID"

    # Valid token -> 200 and consumes token
    ok_resp = client.get(f"/api/ack/{raw_token}")
    assert ok_resp.status_code == 200
    assert "phone" not in ok_resp.json()

    # Reused token -> 409 TOKEN_USED
    reused_resp = client.get(f"/api/ack/{raw_token}")
    assert reused_resp.status_code == 409
    assert reused_resp.json()["code"] == "TOKEN_USED"

    # Expired token -> 410 TOKEN_EXPIRED
    c1 = (
        db_session.query(FamilyContact)
        .filter(FamilyContact.elder_id == 1, FamilyContact.priority == 1)
        .one()
    )
    _, exp_raw = tokens.create_ack_token(
        db=db_session,
        incident_id=inc.id,
        contact_id=c1.id,
        ttl_minutes=5,
        now=t0,
    )
    db_session.commit()
    with pytest.raises(Exception) as exp_exc:
        escalation.acknowledge_via_token(
            db=db_session,
            raw_token=exp_raw,
            settings=settings,
            now=t0 + timedelta(minutes=10),
        )
    assert getattr(exp_exc.value, "code", None) == "TOKEN_EXPIRED"

    # Confirm 500 error path redaction covers /api/ack/{token}
    with caplog.at_level(logging.ERROR, logger="eldershield"):
        err_app = client.app
        monkeypatch.setattr(
            escalation,
            "acknowledge_via_token",
            lambda **_kwargs: (_ for _ in ()).throw(RuntimeError("unexpected failure")),
        )
        err_client = TestClient(err_app, raise_server_exceptions=False)
        res_500 = err_client.get(f"/api/ack/{raw_token}")
        assert res_500.status_code == 500

    eldershield_msgs = [
        r.getMessage() for r in caplog.records if r.name == "eldershield"
    ]
    assert any("/api/ack/[redacted]" in m for m in eldershield_msgs)
    assert all(raw_token not in m for m in eldershield_msgs)

    # Confirm DemoNotificationAdapter.send_demo direct call and uvicorn.access filter
    uv_logger = logging.getLogger("uvicorn.access")
    with caplog.at_level(logging.INFO, logger="uvicorn.access"):
        uv_logger.info('127.0.0.1 - "GET /api/ack/%s HTTP/1.1" 200', raw_token)
    uv_msgs = [r.getMessage() for r in caplog.records if r.name == "uvicorn.access"]
    assert any("/api/ack/[redacted]" in m for m in uv_msgs)
    assert all(raw_token not in m for m in uv_msgs)

    direct_log = DemoNotificationAdapter().send_demo(db_session, c1, inc)
    assert direct_log.channel == "DEMO_SIMULATED"
    assert direct_log.status == "SIMULATED_SENT"


def test_atomic_rollback_prevents_partial_escalation_on_crash(
    db_session: Session,
) -> None:
    """If notification write fails mid-tick, the claim update is rolled back atomically."""

    class _CrashingAdapter(NotificationAdapter):
        def send_sos_alert(self, db, contact, incident, ack_link=None, now=None):
            raise RuntimeError("Simulated crash before commit")

    settings = Settings(_env_file=None, sos_cancel_window_sec=5)
    elder = db_session.get(ElderProfile, 1)
    assert elder is not None
    t0 = datetime(2026, 11, 29, 10, 0, 0, tzinfo=timezone.utc)
    inc = escalation.trigger_sos(
        db=db_session, elder=elder, source="button", settings=settings, now=t0
    )

    with pytest.raises(RuntimeError, match="Simulated crash"):
        escalation.tick(
            db=db_session,
            now=t0 + timedelta(seconds=5),
            settings=settings,
            adapter=_CrashingAdapter(),
        )

    db_session.expire_all()
    row = db_session.get(SosIncident, inc.id)
    assert row is not None
    assert row.status == IncidentStatus.PENDING_CANCEL
    assert row.current_level == 0
    assert db_session.query(AckToken).count() == 0
    assert db_session.query(NotificationLog).count() == 0
