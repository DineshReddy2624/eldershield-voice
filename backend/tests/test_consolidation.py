"""Consolidated coverage tests: full authz matrix, concurrent tick races, controllable clock, and inactive auth."""

from datetime import timedelta
from pathlib import Path
import threading
from typing import Any, Dict, List

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from app.config import Settings
from app.database.session import _build_sqlite_engine, init_db
from app.models import (
    CheckinStatus,
    DailyCheckin,
    ElderProfile,
    FamilyContact,
    IncidentEvent,
    IncidentStatus,
    MedicineLog,
    MedicineStatus,
    NotificationLog,
    SosIncident,
    User,
)
from app.services import checkin_service, escalation, medicine_service


def test_inactive_user_rejected_on_login_and_me(
    client_no_scheduler: TestClient, db_session: Session, auth_session: Dict[str, Any]
) -> None:
    """Deactivating an existing auth user blocks both login (403) and Bearer token access (401)."""
    user = db_session.query(User).filter(User.email == "auth-fixture@example.com").one()
    user.is_active = False
    db_session.commit()

    login_resp = client_no_scheduler.post(
        "/api/auth/login",
        json={"email": "auth-fixture@example.com", "password": "StrongPassword123!"},
    )
    assert login_resp.status_code == 403

    me_resp = client_no_scheduler.get("/api/auth/me", headers=auth_session["headers"])
    assert me_resp.status_code == 401


def test_unlinked_authenticated_user_forbidden_across_all_elder_endpoints(
    client_no_scheduler: TestClient,
    db_session: Session,
    seeded_elder: ElderProfile,
    auth_session: Dict[str, Any],
    clock,
) -> None:
    """Unlinked JWT receives 403 FORBIDDEN_ELDER across SOS, medicine, check-in, and SSE endpoints."""
    headers = auth_session["headers"]
    inc = escalation.trigger_sos(
        db=db_session,
        elder=seeded_elder,
        source="button",
        settings=Settings(_env_file=None),
        now=clock.now(),
    )
    med_log_id = medicine_service.tick(db=db_session, now=clock.now())[0]

    checks = [
        client_no_scheduler.post(
            "/api/sos/trigger", headers=headers, json={"elder_id": 1, "source": "button"}
        ),
        client_no_scheduler.post(f"/api/sos/{inc.id}/cancel", headers=headers),
        client_no_scheduler.post(
            f"/api/sos/{inc.id}/acknowledge",
            headers=headers,
            json={"acknowledged_by": "Intruder"},
        ),
        client_no_scheduler.get("/api/sos/active?elder_id=1", headers=headers),
        client_no_scheduler.get("/api/elders/1/incidents", headers=headers),
        client_no_scheduler.post(
            f"/api/medicines/{med_log_id}/respond",
            headers=headers,
            json={"action": "TAKEN"},
        ),
        client_no_scheduler.post(
            "/api/checkin/respond",
            headers=headers,
            json={"elder_id": 1, "action": "SAFE"},
        ),
        client_no_scheduler.get("/api/stream/1", headers=headers),
    ]
    for resp in checks:
        assert resp.status_code == 403
        assert resp.json()["code"] == "FORBIDDEN_ELDER"


def test_concurrent_threaded_ticks_escalate_only_once(tmp_path: Path) -> None:
    """Two threads running escalation.tick() concurrently against the same SQLite DB escalate once."""
    db_file = tmp_path / "concurrent_tick.db"
    eng = _build_sqlite_engine(str(db_file))
    Sess = sessionmaker(autocommit=False, autoflush=False, bind=eng, future=True)
    init_db(target_engine=eng, session_factory=Sess)
    settings = Settings(_env_file=None, sos_cancel_window_sec=5, sos_contact_interval_sec=15)

    try:
        with Sess() as db:
            elder = db.get(ElderProfile, 1)
            assert elder is not None
            inc = escalation.trigger_sos(
                db=db, elder=elder, source="button", settings=settings
            )
            inc_id = inc.id
            due_now = inc.created_at + timedelta(seconds=6)

        barrier = threading.Barrier(2)
        results: List[List[int]] = []
        errors: List[Exception] = []
        lock = threading.Lock()

        def _worker() -> None:
            with Sess() as worker_db:
                barrier.wait(timeout=3.0)
                try:
                    res = escalation.tick(db=worker_db, now=due_now, settings=settings)
                    with lock:
                        results.append(res)
                except Exception as exc:  # pragma: no cover - defensive capture
                    with lock:
                        errors.append(exc)

        t1 = threading.Thread(target=_worker)
        t2 = threading.Thread(target=_worker)
        t1.start()
        t2.start()
        t1.join(timeout=5.0)
        t2.join(timeout=5.0)

        assert errors == []
        claimed_counts = sum(len(r) for r in results)
        assert claimed_counts == 1

        with Sess() as verify_db:
            row = verify_db.get(SosIncident, inc_id)
            assert row is not None
            assert row.status == IncidentStatus.OPEN
            assert row.current_level == 1
            assert verify_db.query(NotificationLog).count() == 1
    finally:
        eng.dispose()


def test_controllable_clock_end_to_end_workflows_without_sleeping(
    fast_client: TestClient,
    db_session: Session,
    seeded_elder: ElderProfile,
    seeded_schedules,
    short_timing_settings: Settings,
    clock,
    monkeypatch,
) -> None:
    """Using ControllableClock and short_timing_settings drives SOS, medicine, and check-in end to end."""
    monkeypatch.setattr("app.services.medicine_service.utcnow", clock.now)
    monkeypatch.setattr("app.services.checkin_service.utcnow", clock.now)
    assert len(seeded_schedules) == 2

    # 1. SOS 1 -> 2 -> 3 -> FAILED using controllable clock
    inc = escalation.trigger_sos(
        db=db_session,
        elder=seeded_elder,
        source="button",
        settings=short_timing_settings,
        now=clock.now(),
    )
    clock.advance(seconds=1)
    escalation.tick(db=db_session, now=clock.now(), settings=short_timing_settings)
    clock.advance(seconds=2)
    escalation.tick(db=db_session, now=clock.now(), settings=short_timing_settings)
    clock.advance(seconds=2)
    escalation.tick(db=db_session, now=clock.now(), settings=short_timing_settings)
    clock.advance(seconds=2)
    escalation.tick(db=db_session, now=clock.now(), settings=short_timing_settings)

    inc_row = db_session.get(SosIncident, inc.id)
    assert inc_row is not None
    assert inc_row.status == IncidentStatus.FAILED

    # 2. Medicine prompt -> retry -> MISSED_UNCONFIRMED at 08:00 IST (02:30Z) -> advance clock to 03:30Z
    clock.set(clock.now().replace(hour=3, minute=30, second=0))
    med_id = medicine_service.tick(
        db=db_session, now=clock.now(), settings=short_timing_settings
    )[0]
    chk_id = checkin_service.tick(
        db=db_session, now=clock.now(), settings=short_timing_settings
    )[0]

    clock.advance(seconds=2)
    medicine_service.tick(db=db_session, now=clock.now(), settings=short_timing_settings)
    checkin_service.tick(db=db_session, now=clock.now(), settings=short_timing_settings)

    clock.advance(seconds=2)
    medicine_service.tick(db=db_session, now=clock.now(), settings=short_timing_settings)
    checkin_service.tick(db=db_session, now=clock.now(), settings=short_timing_settings)

    clock.advance(seconds=2)
    checkin_service.tick(db=db_session, now=clock.now(), settings=short_timing_settings)

    med_row = db_session.get(MedicineLog, med_id)
    chk_row = db_session.get(DailyCheckin, chk_id)
    assert med_row is not None and med_row.status == MedicineStatus.MISSED_UNCONFIRMED
    assert chk_row is not None and chk_row.status == CheckinStatus.UNCONFIRMED
    assert fast_client.get("/api/checkin/status").json()["status"] == "UNCONFIRMED"


def test_early_checkin_safe_all_contacts_disabled_and_404_error_paths(
    client_no_scheduler: TestClient,
    db_session: Session,
    seeded_elder: ElderProfile,
    clock,
) -> None:
    """Early SAFE check-in persists without prior tick; all disabled contacts mark SOS FAILED; unknown IDs return 404."""
    # Early SAFE check-in before tick() runs
    safe_resp = client_no_scheduler.post(
        "/api/checkin/respond", json={"elder_id": seeded_elder.id, "action": "SAFE"}
    )
    assert safe_resp.status_code == 200
    assert safe_resp.json()["status"] == "SAFE"
    assert client_no_scheduler.get("/api/checkin/status").json()["status"] == "SAFE"

    # Unknown log/checkin/incident IDs -> 404
    assert (
        client_no_scheduler.post(
            "/api/medicines/99999/respond", json={"action": "TAKEN"}
        ).status_code
        == 404
    )
    assert (
        client_no_scheduler.post(
            "/api/incidents/99999/respond",
            json={"type": "CHECKIN", "action": "SAFE"},
        ).status_code
        == 404
    )
    assert client_no_scheduler.post("/api/sos/99999/cancel").status_code == 404
    assert (
        client_no_scheduler.post(
            "/api/sos/99999/acknowledge", json={"acknowledged_by": "Nobody"}
        ).status_code
        == 404
    )

    # All contacts disabled -> skips 1, 2, 3 and sets FAILED + CALL_112_SUGGESTED immediately
    for contact in (
        db_session.query(FamilyContact)
        .filter(FamilyContact.elder_id == seeded_elder.id)
        .all()
    ):
        contact.enabled = False
    db_session.commit()

    settings = Settings(_env_file=None, sos_cancel_window_sec=5)
    inc = escalation.trigger_sos(
        db=db_session, elder=seeded_elder, source="button", settings=settings, now=clock.now()
    )
    escalation.tick(db=db_session, now=clock.now() + timedelta(seconds=5), settings=settings)

    inc_row = db_session.get(SosIncident, inc.id)
    assert inc_row is not None and inc_row.status == IncidentStatus.FAILED
    events_rows = (
        db_session.query(IncidentEvent)
        .filter(IncidentEvent.incident_id == inc.id)
        .all()
    )
    assert any(ev.event == "CALL_112_SUGGESTED" for ev in events_rows)
