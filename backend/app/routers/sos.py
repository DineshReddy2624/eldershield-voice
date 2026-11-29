"""SOS trigger, cancel, acknowledgement, active status, and history endpoints."""

from typing import List, Optional

from fastapi import APIRouter, Depends, Path, Query, status
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.core.deps import get_optional_elder_device
from app.core.time import utcnow
from app.database.session import get_db
from app.models import ElderDevice, ElderProfile, User
from app.schemas.sos import (
    AckSummaryResponse,
    IncidentRespondRequest,
    IncidentRespondResponse,
    SosAcknowledgeRequest,
    SosCancelRequest,
    SosIncidentResponse,
    SosTriggerRequest,
)
from app.services import checkin_service, escalation, medicine_service
from app.services.elder_service import (
    authorize_elder_access,
    get_elder_access,
    get_optional_current_user,
    resolve_query_elder_access,
)

router = APIRouter(prefix="/api", tags=["SOS"])


@router.post(
    "/sos/trigger",
    response_model=SosIncidentResponse,
    status_code=status.HTTP_201_CREATED,
)
def trigger_sos_incident(
    payload: SosTriggerRequest,
    user: Optional[User] = Depends(get_optional_current_user),
    device: Optional[ElderDevice] = Depends(get_optional_elder_device),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> SosIncidentResponse:
    """Trigger a new SOS incident (or return the active incident if one already exists)."""
    elder = authorize_elder_access(
        elder_id=payload.elder_id, user=user, db=db, settings=settings, device=device
    )
    return escalation.trigger_sos(
        db=db, elder=elder, source=payload.source, settings=settings
    )


@router.post("/sos/{incident_id}/cancel", response_model=SosIncidentResponse)
def cancel_sos_incident(
    incident_id: int,
    payload: Optional[SosCancelRequest] = None,
    user: Optional[User] = Depends(get_optional_current_user),
    device: Optional[ElderDevice] = Depends(get_optional_elder_device),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> SosIncidentResponse:
    """Cancel an SOS incident while still in PENDING_CANCEL before the cancel deadline."""
    _ = payload
    return escalation.cancel_sos(
        db=db, incident_id=incident_id, user=user, settings=settings, device=device
    )


@router.post("/sos/{incident_id}/acknowledge", response_model=SosIncidentResponse)
def acknowledge_sos_dashboard(
    incident_id: int,
    payload: SosAcknowledgeRequest,
    user: Optional[User] = Depends(get_optional_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> SosIncidentResponse:
    """Acknowledge an active SOS incident from the family dashboard."""
    return escalation.acknowledge_from_dashboard(
        db=db,
        incident_id=incident_id,
        payload=payload,
        user=user,
        settings=settings,
    )


@router.get("/sos/active", response_model=Optional[SosIncidentResponse])
def get_active_sos_incident(
    elder_id: Optional[int] = Query(default=None, ge=1),
    user: Optional[User] = Depends(get_optional_current_user),
    device: Optional[ElderDevice] = Depends(get_optional_elder_device),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> Optional[SosIncidentResponse]:
    """Return the active SOS incident for the requested (or default demo) elder."""
    elder = resolve_query_elder_access(
        elder_id=elder_id, user=user, db=db, settings=settings, device=device
    )
    return escalation.get_active_sos(db=db, elder=elder, settings=settings)


@router.get("/ack/{token}", response_model=AckSummaryResponse)
def acknowledge_with_token(
    token: str = Path(..., min_length=1, max_length=128),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AckSummaryResponse:
    """Acknowledge an SOS incident using an expiring single-use token."""
    return escalation.acknowledge_via_token(
        db=db, raw_token=token, settings=settings
    )


@router.get("/elders/{elder_id}/incidents", response_model=List[SosIncidentResponse])
def get_elder_incidents(
    elder: ElderProfile = Depends(get_elder_access),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> List[SosIncidentResponse]:
    """Return SOS incident history, response times, and event timelines for an elder."""
    return escalation.list_elder_incidents(db=db, elder=elder, settings=settings)


@router.post("/incidents/{item_id}/respond", response_model=IncidentRespondResponse)
def respond_incident_alias(
    item_id: int,
    payload: IncidentRespondRequest,
    user: Optional[User] = Depends(get_optional_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> IncidentRespondResponse:
    """
    Documented compatibility alias resolving explicit `type` (MEDICINE or CHECKIN)
    to the corresponding medicine log or daily check-in response.
    """
    if payload.type == "MEDICINE":
        med_res = medicine_service.respond_to_medicine_log(
            db=db,
            log_id=item_id,
            action=payload.action,
            user=user,
            settings=settings,
            expected_elder_id=payload.elder_id,
        )
        return IncidentRespondResponse(
            id=med_res.medicine_log_id,
            action=payload.action,
            status=med_res.status.value,
            recorded_at=med_res.responded_at or utcnow(),
        )

    chk_res = checkin_service.respond_to_checkin_by_id(
        db=db,
        checkin_id=item_id,
        user=user,
        settings=settings,
        expected_elder_id=payload.elder_id,
    )
    return IncidentRespondResponse(
        id=chk_res.checkin_id,
        action=payload.action,
        status=chk_res.status.value,
        recorded_at=chk_res.responded_at,
    )
