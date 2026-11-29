"""Demo Mode simulation and database reset service."""

from datetime import datetime
from typing import Optional

from sqlalchemy.orm import Session

from app.config import Settings
from app.core.exceptions import AppError
from app.models import (
    AckToken,
    DailyCheckin,
    DemoProfile,
    ElderFamilyLink,
    ElderProfile,
    FamilyContact,
    IncidentEvent,
    Medicine,
    MedicineLog,
    NotificationLog,
    Schedule,
    SosIncident,
)
from app.schemas.demo import (
    DemoResetResponse,
    DemoSimulationResponse,
    DemoTriggerSosRequest,
)
from app.seed import seed_demo_data
from app.services import escalation, events, scheduler
from app.services.elder_service import get_demo_elder

DEMO_ACCEL_CANCEL_WINDOW_SEC = 2
DEMO_ACCEL_CONTACT_INTERVAL_SEC = 3


def _require_demo_mode(settings: Settings) -> None:
    """Reject demo control actions with 404 when APP_ENV is not 'demo'."""
    if not settings.is_demo_mode:
        raise AppError(
            404,
            "DEMO_MODE_DISABLED",
            "Demo endpoints are disabled outside Demo Mode.",
        )


def start_demo_sos(
    db: Session,
    settings: Settings,
    payload: Optional[DemoTriggerSosRequest] = None,
    now: Optional[datetime] = None,
) -> DemoSimulationResponse:
    """
    Start an accelerated simulated SOS incident for the seeded demo elder.

    Stores per-incident timing overrides without mutating global settings and
    respects the duplicate-active-incident rule.
    """
    _require_demo_mode(settings)

    if payload is not None and payload.elder_id is not None:
        elder = (
            db.query(ElderProfile)
            .filter(ElderProfile.id == payload.elder_id)
            .first()
        )
        if elder is None:
            raise AppError(404, "ELDER_NOT_FOUND", "Elder profile not found.")
    else:
        elder = get_demo_elder(db)

    accelerated = payload.accelerated if payload is not None else True
    cancel_window = (
        DEMO_ACCEL_CANCEL_WINDOW_SEC
        if accelerated
        else settings.sos_cancel_window_sec
    )
    contact_interval = (
        DEMO_ACCEL_CONTACT_INTERVAL_SEC
        if accelerated
        else settings.sos_contact_interval_sec
    )

    incident_res = escalation.trigger_sos(
        db=db,
        elder=elder,
        source="demo",
        settings=settings,
        now=now,
        cancel_window_sec_override=cancel_window,
        contact_interval_sec_override=contact_interval,
    )
    incident_row = (
        db.query(SosIncident).filter(SosIncident.id == incident_res.id).first()
    )
    effective_interval = (
        incident_row.contact_interval_sec_override
        if incident_row is not None and incident_row.contact_interval_sec_override is not None
        else settings.sos_contact_interval_sec
    )

    return DemoSimulationResponse(
        demo_mode=True,
        simulated=True,
        channel="DEMO_SIMULATED",
        message="Accelerated simulated SOS started (DEMO_SIMULATED; simulated alerts only, no real SMS or external calls placed).",
        incident_id=incident_res.id,
        status=incident_res.status.value,
        cancel_window_sec=cancel_window,
        contact_interval_sec=effective_interval,
    )


def reset_demo_environment(
    db: Session,
    settings: Settings,
) -> DemoResetResponse:
    """
    Pause scheduler ticks, wipe elder-domain tables (preserving users), reseed
    deterministic fake data, and safely clear/re-open SSE streams.
    """
    _require_demo_mode(settings)

    with scheduler.pause_ticks():
        for model in (
            AckToken,
            NotificationLog,
            IncidentEvent,
            SosIncident,
            MedicineLog,
            DailyCheckin,
            Schedule,
            Medicine,
            FamilyContact,
            ElderFamilyLink,
            ElderProfile,
            DemoProfile,
        ):
            db.query(model).delete(synchronize_session=False)
        db.commit()

        seed_demo_data(db)
        events.reset_streams()
        demo_elder = get_demo_elder(db)

    return DemoResetResponse(
        demo_mode=True,
        simulated=True,
        reset_completed=True,
        elder_id=demo_elder.id,
        message="Demo environment reset to seeded baseline (user accounts preserved).",
    )
