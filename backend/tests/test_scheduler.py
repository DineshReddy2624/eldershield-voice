"""Tests for Step 6 asyncio background scheduler worker, error isolation, and restart recovery."""

import asyncio
from datetime import datetime, timedelta, timezone
import logging
from pathlib import Path
import time

from fastapi.testclient import TestClient
import pytest
from sqlalchemy.orm import sessionmaker

import app.database.session as session_module
from app.config import Settings, get_settings
from app.core.time import utcnow
from app.database.session import _build_sqlite_engine, get_db, init_db
from app.main import create_application
from app.models import ElderProfile, IncidentEvent, IncidentStatus, SosIncident
from app.services import checkin_service, escalation, medicine_service, scheduler


def test_scheduler_starts_and_stops_cleanly_in_lifespan() -> None:
    """Worker starts during FastAPI lifespan, exposes scheduler_running=True, and stops cleanly."""
    assert scheduler.is_running() is False
    app = create_application()
    with TestClient(app) as client:
        assert scheduler.is_running() is True
        resp = client.get("/api/config/status")
        assert resp.status_code == 200
        assert resp.json()["scheduler_running"] is True

    assert scheduler.is_running() is False


def test_scheduler_disabled_starts_no_task(monkeypatch: pytest.MonkeyPatch) -> None:
    """When SCHEDULER_ENABLED=false, lifespan starts no background scheduler task."""
    monkeypatch.setenv("SCHEDULER_ENABLED", "false")
    get_settings.cache_clear()
    try:
        app = create_application()
        with TestClient(app) as client:
            assert scheduler.is_running() is False
            resp = client.get("/api/config/status")
            assert resp.status_code == 200
            assert resp.json()["scheduler_running"] is False
    finally:
        get_settings.cache_clear()


def test_exception_in_one_tick_does_not_stop_loop_or_other_ticks(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """An exception in escalation.tick must not halt medicine/checkin ticks or crash run_forever."""
    med_calls = 0
    chk_calls = 0
    stop_evt = asyncio.Event()

    def _boom_escalation(**_kwargs):
        raise RuntimeError(
            "boom secret-token-abc +919876543210 https://example.com/ack/secret"
        )

    def _count_medicine(**_kwargs):
        nonlocal med_calls
        med_calls += 1
        return []

    def _count_checkin(**_kwargs):
        nonlocal chk_calls
        chk_calls += 1
        if chk_calls >= 2:
            stop_evt.set()
        return []

    monkeypatch.setattr(escalation, "tick", _boom_escalation)
    monkeypatch.setattr(medicine_service, "tick", _count_medicine)
    monkeypatch.setattr(checkin_service, "tick", _count_checkin)

    with caplog.at_level(logging.ERROR, logger="eldershield.scheduler"):
        asyncio.run(
            scheduler.run_forever(
                stop_event=stop_evt,
                settings=Settings(_env_file=None),
                poll_seconds=0.01,
            )
        )

    assert med_calls >= 2
    assert chk_calls >= 2
    sched_logs = [
        r.getMessage() for r in caplog.records if r.name == "eldershield.scheduler"
    ]
    assert len(sched_logs) >= 2
    assert all("RuntimeError" in msg for msg in sched_logs)
    assert all("secret-token-abc" not in msg for msg in sched_logs)
    assert all("+919876543210" not in msg for msg in sched_logs)
    assert all("https://example.com" not in msg for msg in sched_logs)


def test_restart_recovery_with_tick_after_engine_dispose(tmp_path: Path) -> None:
    """Persisted SOS incident resumes from DB after disposing engine without duplicate events."""
    db_file = tmp_path / "recovery_tick.db"
    t0 = datetime(2026, 11, 29, 12, 0, 0, tzinfo=timezone.utc)
    settings = Settings(_env_file=None, sos_cancel_window_sec=5, sos_contact_interval_sec=15)

    # Boot 1: create incident then dispose engine
    eng1 = _build_sqlite_engine(str(db_file))
    Sess1 = sessionmaker(autocommit=False, autoflush=False, bind=eng1, future=True)
    init_db(target_engine=eng1, session_factory=Sess1)
    with Sess1() as db1:
        elder = db1.get(ElderProfile, 1)
        assert elder is not None
        inc = escalation.trigger_sos(
            db=db1, elder=elder, source="button", settings=settings, now=t0
        )
        inc_id = inc.id
    eng1.dispose()

    # Boot 2: fresh engine & session, overdue by several intervals -> advances ONE level only
    eng2 = _build_sqlite_engine(str(db_file))
    Sess2 = sessionmaker(autocommit=False, autoflush=False, bind=eng2, future=True)
    try:
        with Sess2() as db2:
            processed = escalation.tick(
                db=db2, now=t0 + timedelta(minutes=5), settings=settings
            )
            assert processed == [inc_id]
            row = db2.get(SosIncident, inc_id)
            assert row is not None
            assert row.status == IncidentStatus.OPEN
            assert row.current_level == 1

            events_rows = (
                db2.query(IncidentEvent)
                .filter(IncidentEvent.incident_id == inc_id)
                .order_by(IncidentEvent.id.asc())
                .all()
            )
            trigger_events = [e for e in events_rows if "TRIGGERED" in e.event]
            alert_events = [e for e in events_rows if "ALERTED" in e.event]
            assert len(trigger_events) == 1
            assert len(alert_events) == 1
    finally:
        eng2.dispose()


def test_real_worker_escalates_sos_automatically_and_survives_restart(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """End-to-end: real asyncio worker escalates SOS automatically and resumes after restart."""
    db_file = tmp_path / "worker_restart.db"

    def _build_app_with_settings(custom_settings: Settings):
        eng = _build_sqlite_engine(str(db_file))
        Sess = sessionmaker(autocommit=False, autoflush=False, bind=eng, future=True)
        monkeypatch.setattr(session_module, "engine", eng)
        monkeypatch.setattr(session_module, "SessionLocal", Sess)
        monkeypatch.setattr(session_module, "ACTIVE_DATABASE_MODE", "sqlite")

        app = create_application()

        def _override_db():
            db = Sess()
            try:
                yield db
            finally:
                db.close()

        app.dependency_overrides[get_db] = _override_db
        app.dependency_overrides[get_settings] = lambda: custom_settings
        return app, eng, Sess

    # Process 1: real worker starts, triggers SOS with 0s cancel window, escalates to level 1
    s1 = Settings(
        _env_file=None,
        sos_cancel_window_sec=0,
        sos_contact_interval_sec=60,
        scheduler_poll_sec=1,
        scheduler_enabled=True,
    )
    app1, eng1, Sess1 = _build_app_with_settings(s1)
    with TestClient(app1) as c1:
        trig = c1.post("/api/sos/trigger", json={"elder_id": 1, "source": "button"})
        assert trig.status_code == 201
        inc_id = trig.json()["id"]

        deadline = time.monotonic() + 3.0
        escalated_lvl1 = False
        while time.monotonic() < deadline:
            active = c1.get("/api/sos/active").json()
            if active and active["status"] == "OPEN" and active["current_level"] == 1:
                escalated_lvl1 = True
                break
            time.sleep(0.05)
        assert escalated_lvl1 is True
    app1.dependency_overrides.clear()

    # Simulate downtime passing past the level-1 deadline before Process 2 boots
    with Sess1() as db_gap:
        row = db_gap.get(SosIncident, inc_id)
        assert row is not None
        row.next_escalation_at = utcnow() - timedelta(seconds=1)
        db_gap.commit()
    eng1.dispose()

    # Process 2: fresh app & engine; real worker resumes and advances level 1 -> level 2
    s2 = Settings(
        _env_file=None,
        sos_cancel_window_sec=5,
        sos_contact_interval_sec=60,
        scheduler_poll_sec=1,
        scheduler_enabled=True,
    )
    app2, eng2, _ = _build_app_with_settings(s2)
    try:
        with TestClient(app2) as c2:
            deadline = time.monotonic() + 3.0
            escalated_lvl2 = False
            while time.monotonic() < deadline:
                active = c2.get("/api/sos/active").json()
                if active and active["status"] == "OPEN" and active["current_level"] == 2:
                    escalated_lvl2 = True
                    break
                time.sleep(0.05)
            assert escalated_lvl2 is True

            history = c2.get("/api/elders/1/incidents").json()
            assert len(history) == 1
            ev_names = [e["event"] for e in history[0]["events"]]
            assert ev_names.count("CONTACT_1_ALERTED (simulated)") == 1
            assert ev_names.count("CONTACT_2_ALERTED (simulated)") == 1
    finally:
        app2.dependency_overrides.clear()
        eng2.dispose()
