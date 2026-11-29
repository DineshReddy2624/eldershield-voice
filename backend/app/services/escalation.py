"""Persisted SOS escalation state machine, acknowledgement, and timeline service."""

from datetime import datetime, timedelta
from typing import List, Optional

from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.core.exceptions import AppError
from app.core.time import ensure_utc, utcnow
from app.models import (
    ElderProfile,
    FamilyContact,
    IncidentEvent,
    IncidentStatus,
    SosIncident,
    User,
)
from app.schemas.sos import (
    AckSummaryResponse,
    IncidentEventResponse,
    SosAcknowledgeRequest,
    SosIncidentResponse,
)
from app.services import events, tokens
from app.services.elder_service import authorize_elder_access
from app.services.notification import DemoNotificationAdapter, NotificationAdapter

MAX_ESCALATION_LEVEL = 3


def _build_incident_response(
    incident: SosIncident,
    db: Session,
    settings: Settings,
) -> SosIncidentResponse:
    """Assemble an SosIncidentResponse with ordered timeline events and response time."""
    event_rows = (
        db.query(IncidentEvent)
        .filter(IncidentEvent.incident_id == incident.id)
        .order_by(IncidentEvent.event_time.asc(), IncidentEvent.id.asc())
        .all()
    )

    response_time_sec: Optional[float] = None
    if incident.acknowledged_at is not None:
        delta = ensure_utc(incident.acknowledged_at) - ensure_utc(incident.created_at)
        response_time_sec = round(max(delta.total_seconds(), 0.0), 3)

    return SosIncidentResponse(
        id=incident.id,
        elder_id=incident.elder_id,
        status=incident.status,
        current_level=incident.current_level,
        next_escalation_at=incident.next_escalation_at,
        created_at=incident.created_at,
        acknowledged_at=incident.acknowledged_at,
        acknowledged_by=incident.acknowledged_by,
        response_time_sec=response_time_sec,
        events=[IncidentEventResponse.model_validate(ev) for ev in event_rows],
        call_112_available=(incident.status == IncidentStatus.FAILED),
        demo_mode=settings.is_demo_mode,
    )


def trigger_sos(
    db: Session,
    elder: ElderProfile,
    source: str = "button",
    settings: Optional[Settings] = None,
    now: Optional[datetime] = None,
    cancel_window_sec_override: Optional[int] = None,
    contact_interval_sec_override: Optional[int] = None,
) -> SosIncidentResponse:
    """
    Create a new PENDING_CANCEL SOS incident or return the existing active incident.

    Prevents duplicate active incidents for the same elder.
    """
    active_settings = settings or get_settings()
    existing = (
        db.query(SosIncident)
        .filter(
            SosIncident.elder_id == elder.id,
            SosIncident.status.in_(
                [IncidentStatus.PENDING_CANCEL, IncidentStatus.OPEN]
            ),
        )
        .order_by(SosIncident.id.desc())
        .first()
    )
    if existing is not None:
        return _build_incident_response(existing, db, active_settings)

    current_time = ensure_utc(now) if now is not None else utcnow()
    cancel_window_sec = (
        cancel_window_sec_override
        if cancel_window_sec_override is not None
        else active_settings.sos_cancel_window_sec
    )
    cancel_deadline = current_time + timedelta(seconds=cancel_window_sec)

    incident = SosIncident(
        elder_id=elder.id,
        status=IncidentStatus.PENDING_CANCEL,
        current_level=0,
        next_escalation_at=cancel_deadline,
        created_at=current_time,
        contact_interval_sec_override=contact_interval_sec_override,
    )
    db.add(incident)
    db.flush()

    event_label = f"SOS_TRIGGERED_{source.upper()}"
    if active_settings.is_demo_mode:
        event_label = f"{event_label} (simulated)"

    db.add(
        IncidentEvent(
            incident_id=incident.id,
            event=event_label,
            contact_id=None,
            level=0,
            channel="DEMO_SIMULATED",
            delivery_status="RECORDED",
            event_time=current_time,
        )
    )
    db.commit()
    db.refresh(incident)

    events.publish(
        elder.id,
        "incident_event",
        {
            "incident_id": incident.id,
            "event": event_label,
            "level": 0,
            "channel": "DEMO_SIMULATED",
            "delivery_status": "RECORDED",
        },
    )
    events.publish(
        elder.id,
        "sos_update",
        {
            "incident_id": incident.id,
            "status": incident.status.value,
            "current_level": incident.current_level,
        },
    )
    return _build_incident_response(incident, db, active_settings)


def cancel_sos(
    db: Session,
    incident_id: int,
    user: Optional[User],
    settings: Settings,
    now: Optional[datetime] = None,
    device: Optional[object] = None,
) -> SosIncidentResponse:
    """Cancel an SOS incident only while PENDING_CANCEL and before next_escalation_at."""
    incident = db.query(SosIncident).filter(SosIncident.id == incident_id).first()
    if incident is None:
        raise AppError(404, "INCIDENT_NOT_FOUND", "SOS incident not found.")

    authorize_elder_access(
        elder_id=incident.elder_id, user=user, db=db, settings=settings, device=device
    )

    current_time = ensure_utc(now) if now is not None else utcnow()
    updated = (
        db.query(SosIncident)
        .filter(
            SosIncident.id == incident.id,
            SosIncident.status == IncidentStatus.PENDING_CANCEL,
            SosIncident.next_escalation_at > current_time,
        )
        .update(
            {
                "status": IncidentStatus.CANCELLED,
                "next_escalation_at": None,
            },
            synchronize_session=False,
        )
    )
    if updated == 0:
        db.rollback()
        raise AppError(
            409,
            "SOS_NOT_CANCELLABLE",
            "SOS incident can only be cancelled during the active cancel window.",
        )

    event_label = "SOS_CANCELLED (simulated)" if settings.is_demo_mode else "SOS_CANCELLED"
    db.add(
        IncidentEvent(
            incident_id=incident.id,
            event=event_label,
            contact_id=None,
            level=incident.current_level,
            channel="DEMO_SIMULATED",
            delivery_status="CANCELLED",
            event_time=current_time,
        )
    )
    db.commit()
    db.expire(incident)
    db.refresh(incident)

    events.publish(
        incident.elder_id,
        "incident_event",
        {
            "incident_id": incident.id,
            "event": event_label,
            "level": incident.current_level,
            "channel": "DEMO_SIMULATED",
            "delivery_status": "CANCELLED",
        },
    )
    events.publish(
        incident.elder_id,
        "sos_update",
        {
            "incident_id": incident.id,
            "status": incident.status.value,
            "current_level": incident.current_level,
        },
    )
    return _build_incident_response(incident, db, settings)


def _acknowledge_incident(
    db: Session,
    incident: SosIncident,
    acknowledged_by: str,
    contact_id: Optional[int],
    ack_time: datetime,
    settings: Settings,
) -> SosIncident:
    """Atomically transition an active incident to ACKNOWLEDGED and record timeline event."""
    updated = (
        db.query(SosIncident)
        .filter(
            SosIncident.id == incident.id,
            SosIncident.status.in_(
                [IncidentStatus.PENDING_CANCEL, IncidentStatus.OPEN]
            ),
        )
        .update(
            {
                "status": IncidentStatus.ACKNOWLEDGED,
                "acknowledged_at": ack_time,
                "acknowledged_by": acknowledged_by,
                "next_escalation_at": None,
            },
            synchronize_session=False,
        )
    )
    if updated == 0:
        raise AppError(409, "SOS_NOT_ACTIVE", "SOS incident is no longer active.")

    event_label = (
        "SOS_ACKNOWLEDGED (simulated)" if settings.is_demo_mode else "SOS_ACKNOWLEDGED"
    )
    db.add(
        IncidentEvent(
            incident_id=incident.id,
            event=event_label,
            contact_id=contact_id,
            level=incident.current_level,
            channel="DEMO_SIMULATED",
            delivery_status="ACKNOWLEDGED",
            event_time=ack_time,
        )
    )
    db.flush()
    db.expire(incident)
    db.refresh(incident)
    return incident


def acknowledge_via_token(
    db: Session,
    raw_token: str,
    settings: Settings,
    now: Optional[datetime] = None,
) -> AckSummaryResponse:
    """Acknowledge an active SOS incident using a single-use expiring token."""
    current_time = ensure_utc(now) if now is not None else utcnow()
    try:
        token_row = tokens.consume_ack_token(db, raw_token=raw_token, now=current_time)
        incident = (
            db.query(SosIncident)
            .filter(SosIncident.id == token_row.incident_id)
            .first()
        )
        if incident is None:
            raise AppError(404, "INCIDENT_NOT_FOUND", "SOS incident not found.")

        elder = (
            db.query(ElderProfile).filter(ElderProfile.id == incident.elder_id).first()
        )
        if elder is None:
            raise AppError(404, "ELDER_NOT_FOUND", "Elder profile not found.")

        incident = _acknowledge_incident(
            db=db,
            incident=incident,
            acknowledged_by=str(token_row.contact_id),
            contact_id=token_row.contact_id,
            ack_time=current_time,
            settings=settings,
        )
        db.commit()
    except Exception:
        db.rollback()
        raise

    events.publish(
        elder.id,
        "incident_event",
        {
            "incident_id": incident.id,
            "event": "SOS_ACKNOWLEDGED (simulated)" if settings.is_demo_mode else "SOS_ACKNOWLEDGED",
            "contact_id": token_row.contact_id,
            "level": incident.current_level,
            "channel": "DEMO_SIMULATED",
            "delivery_status": "ACKNOWLEDGED",
        },
    )
    events.publish(
        elder.id,
        "sos_update",
        {
            "incident_id": incident.id,
            "status": incident.status.value,
            "current_level": incident.current_level,
        },
    )
    first_name = elder.display_name.strip().split()[0]
    return AckSummaryResponse(
        incident_id=incident.id,
        status=incident.status,
        elder_first_name=first_name,
        level=incident.current_level,
        created_at=incident.created_at,
    )


def acknowledge_from_dashboard(
    db: Session,
    incident_id: int,
    payload: SosAcknowledgeRequest,
    user: Optional[User],
    settings: Settings,
    now: Optional[datetime] = None,
) -> SosIncidentResponse:
    """Acknowledge an active SOS incident directly from the family dashboard."""
    incident = db.query(SosIncident).filter(SosIncident.id == incident_id).first()
    if incident is None:
        raise AppError(404, "INCIDENT_NOT_FOUND", "SOS incident not found.")

    authorize_elder_access(
        elder_id=incident.elder_id, user=user, db=db, settings=settings
    )
    current_time = ensure_utc(now) if now is not None else utcnow()

    try:
        incident = _acknowledge_incident(
            db=db,
            incident=incident,
            acknowledged_by=payload.acknowledged_by,
            contact_id=None,
            ack_time=current_time,
            settings=settings,
        )
        db.commit()
    except Exception:
        db.rollback()
        raise

    events.publish(
        incident.elder_id,
        "incident_event",
        {
            "incident_id": incident.id,
            "event": "SOS_ACKNOWLEDGED (simulated)" if settings.is_demo_mode else "SOS_ACKNOWLEDGED",
            "level": incident.current_level,
            "channel": "DEMO_SIMULATED",
            "delivery_status": "ACKNOWLEDGED",
        },
    )
    events.publish(
        incident.elder_id,
        "sos_update",
        {
            "incident_id": incident.id,
            "status": incident.status.value,
            "current_level": incident.current_level,
            "acknowledged_by": incident.acknowledged_by,
        },
    )
    return _build_incident_response(incident, db, settings)


def get_active_sos(
    db: Session, elder: ElderProfile, settings: Settings
) -> Optional[SosIncidentResponse]:
    """Return the active PENDING_CANCEL or OPEN SOS incident for an elder, or None."""
    incident = (
        db.query(SosIncident)
        .filter(
            SosIncident.elder_id == elder.id,
            SosIncident.status.in_(
                [IncidentStatus.PENDING_CANCEL, IncidentStatus.OPEN]
            ),
        )
        .order_by(SosIncident.id.desc())
        .first()
    )
    if incident is None:
        return None
    return _build_incident_response(incident, db, settings)


def list_elder_incidents(
    db: Session, elder: ElderProfile, settings: Settings
) -> List[SosIncidentResponse]:
    """Return an elder's incident history with response times and event timelines."""
    incidents = (
        db.query(SosIncident)
        .filter(SosIncident.elder_id == elder.id)
        .order_by(SosIncident.created_at.desc(), SosIncident.id.desc())
        .all()
    )
    return [_build_incident_response(inc, db, settings) for inc in incidents]


def tick(
    db: Session,
    now: Optional[datetime] = None,
    settings: Optional[Settings] = None,
    adapter: Optional[NotificationAdapter] = None,
) -> List[int]:
    """
    Process due SOS escalation deadlines atomically, advancing at most one alertable level per incident.

    The atomic claim update and resulting event/notification writes commit in one transaction.
    """
    current_time = ensure_utc(now) if now is not None else utcnow()
    active_settings = settings or get_settings()
    active_adapter = adapter or DemoNotificationAdapter()

    due_candidates = (
        db.query(
            SosIncident.id,
            SosIncident.status,
            SosIncident.current_level,
            SosIncident.elder_id,
            SosIncident.contact_interval_sec_override,
        )
        .filter(
            SosIncident.status.in_(
                [IncidentStatus.PENDING_CANCEL, IncidentStatus.OPEN]
            ),
            SosIncident.next_escalation_at.is_not(None),
            SosIncident.next_escalation_at <= current_time,
        )
        .order_by(SosIncident.next_escalation_at.asc(), SosIncident.id.asc())
        .all()
    )

    processed_ids: List[int] = []

    for inc_id, expected_status, expected_level, elder_id, interval_override in due_candidates:
        if expected_level >= MAX_ESCALATION_LEVEL:
            try:
                claimed = (
                    db.query(SosIncident)
                    .filter(
                        SosIncident.id == inc_id,
                        SosIncident.status == IncidentStatus.OPEN,
                        SosIncident.current_level == expected_level,
                        SosIncident.next_escalation_at <= current_time,
                    )
                    .update(
                        {
                            "status": IncidentStatus.FAILED,
                            "next_escalation_at": None,
                        },
                        synchronize_session=False,
                    )
                )
                if claimed != 1:
                    db.rollback()
                    continue

                db.add(
                    IncidentEvent(
                        incident_id=inc_id,
                        event="CALL_112_SUGGESTED",
                        contact_id=None,
                        level=expected_level,
                        channel="DEMO_SIMULATED",
                        delivery_status="FAILED",
                        event_time=current_time,
                    )
                )
                db.commit()
            except Exception:
                db.rollback()
                raise

            events.publish(
                elder_id,
                "incident_event",
                {
                    "incident_id": inc_id,
                    "event": "CALL_112_SUGGESTED",
                    "level": expected_level,
                    "channel": "DEMO_SIMULATED",
                    "delivery_status": "FAILED",
                },
            )
            events.publish(
                elder_id,
                "sos_update",
                {
                    "incident_id": inc_id,
                    "status": IncidentStatus.FAILED.value,
                    "current_level": expected_level,
                    "call_112_available": True,
                },
            )
            processed_ids.append(inc_id)
            continue

        target_level = expected_level + 1
        interval_sec = (
            interval_override
            if interval_override is not None
            else active_settings.sos_contact_interval_sec
        )
        next_deadline = current_time + timedelta(seconds=interval_sec)

        failed_without_contact = False
        try:
            claimed = (
                db.query(SosIncident)
                .filter(
                    SosIncident.id == inc_id,
                    SosIncident.status.in_(
                        [IncidentStatus.PENDING_CANCEL, IncidentStatus.OPEN]
                    ),
                    SosIncident.current_level == expected_level,
                    SosIncident.next_escalation_at <= current_time,
                )
                .update(
                    {
                        "status": IncidentStatus.OPEN,
                        "current_level": target_level,
                        "next_escalation_at": next_deadline,
                    },
                    synchronize_session=False,
                )
            )
            if claimed != 1:
                db.rollback()
                continue

            incident_obj = (
                db.query(SosIncident)
                .execution_options(populate_existing=True)
                .filter(SosIncident.id == inc_id)
                .one()
            )

            skipped_levels: List[int] = []
            alerted = False
            for level in range(target_level, MAX_ESCALATION_LEVEL + 1):
                contact = (
                    db.query(FamilyContact)
                    .filter(
                        FamilyContact.elder_id == elder_id,
                        FamilyContact.priority == level,
                    )
                    .first()
                )
                if contact is not None and contact.enabled:
                    if level != target_level:
                        incident_obj.current_level = level
                        db.flush()

                    _, raw_token = tokens.create_ack_token(
                        db=db,
                        incident_id=inc_id,
                        contact_id=contact.id,
                        ttl_minutes=active_settings.ack_token_ttl_min,
                        now=current_time,
                    )
                    ack_link = f"/ack/{raw_token}"
                    active_adapter.send_sos_alert(
                        db=db,
                        contact=contact,
                        incident=incident_obj,
                        ack_link=ack_link,
                        now=current_time,
                    )
                    alerted = True
                    break

                skipped_levels.append(level)
                db.add(
                    IncidentEvent(
                        incident_id=inc_id,
                        event=f"CONTACT_{level}_SKIPPED (simulated)",
                        contact_id=contact.id if contact is not None else None,
                        level=level,
                        channel="DEMO_SIMULATED",
                        delivery_status="SKIPPED",
                        event_time=current_time,
                    )
                )

            if not alerted:
                incident_obj.status = IncidentStatus.FAILED
                incident_obj.current_level = MAX_ESCALATION_LEVEL
                incident_obj.next_escalation_at = None
                db.add(
                    IncidentEvent(
                        incident_id=inc_id,
                        event="CALL_112_SUGGESTED",
                        contact_id=None,
                        level=MAX_ESCALATION_LEVEL,
                        channel="DEMO_SIMULATED",
                        delivery_status="FAILED",
                        event_time=current_time,
                    )
                )
                failed_without_contact = True

            db.commit()
        except Exception:
            db.rollback()
            raise

        for skipped_lvl in skipped_levels:
            events.publish(
                elder_id,
                "incident_event",
                {
                    "incident_id": inc_id,
                    "event": f"CONTACT_{skipped_lvl}_SKIPPED (simulated)",
                    "level": skipped_lvl,
                    "channel": "DEMO_SIMULATED",
                    "delivery_status": "SKIPPED",
                },
            )

        if failed_without_contact:
            events.publish(
                elder_id,
                "incident_event",
                {
                    "incident_id": inc_id,
                    "event": "CALL_112_SUGGESTED",
                    "level": MAX_ESCALATION_LEVEL,
                    "channel": "DEMO_SIMULATED",
                    "delivery_status": "FAILED",
                },
            )
            events.publish(
                elder_id,
                "sos_update",
                {
                    "incident_id": inc_id,
                    "status": IncidentStatus.FAILED.value,
                    "current_level": MAX_ESCALATION_LEVEL,
                    "call_112_available": True,
                },
            )
        else:
            events.publish(
                elder_id,
                "sos_update",
                {
                    "incident_id": inc_id,
                    "status": IncidentStatus.OPEN.value,
                    "current_level": incident_obj.current_level,
                },
            )
        processed_ids.append(inc_id)

    return processed_ids
