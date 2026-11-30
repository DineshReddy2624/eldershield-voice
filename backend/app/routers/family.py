"""Family contact and schedule management endpoints."""

from typing import List, Union

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.models import ElderProfile
from app.schemas.contacts import (
    ContactResponse,
    ContactsBatchUpsertRequest,
    ContactUpsertRequest,
)
from app.schemas.schedules import ScheduleCreateRequest, ScheduleResponse, ScheduleUpdateRequest
from app.services.elder_service import (
    get_elder_access,
    list_elder_contacts,
    upsert_elder_contacts,
)
from app.services.schedule_service import (
    create_elder_schedule,
    delete_elder_schedule,
    list_elder_schedules,
    update_elder_schedule,
)

router = APIRouter(prefix="/api/elders", tags=["Family"])


@router.get("/{elder_id}/contacts", response_model=List[ContactResponse])
def get_contacts(
    elder: ElderProfile = Depends(get_elder_access),
    db: Session = Depends(get_db),
) -> List[ContactResponse]:
    """List priority 1-3 emergency contacts for an elder."""
    return list_elder_contacts(elder=elder, db=db)


@router.post("/{elder_id}/contacts", response_model=List[ContactResponse])
def upsert_contacts(
    payload: Union[ContactUpsertRequest, ContactsBatchUpsertRequest],
    elder: ElderProfile = Depends(get_elder_access),
    db: Session = Depends(get_db),
) -> List[ContactResponse]:
    """Add or update priority 1-3 contacts for an elder."""
    return upsert_elder_contacts(elder=elder, payload=payload, db=db)


@router.get("/{elder_id}/schedules", response_model=List[ScheduleResponse])
def get_schedules(
    elder: ElderProfile = Depends(get_elder_access),
    db: Session = Depends(get_db),
) -> List[ScheduleResponse]:
    """List medicine and daily check-in schedules for an elder."""
    return list_elder_schedules(elder=elder, db=db)


@router.post(
    "/{elder_id}/schedules",
    response_model=ScheduleResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_schedule(
    payload: ScheduleCreateRequest,
    elder: ElderProfile = Depends(get_elder_access),
    db: Session = Depends(get_db),
) -> ScheduleResponse:
    """Create a medicine or daily check-in schedule for an elder."""
    return create_elder_schedule(elder=elder, payload=payload, db=db)


@router.put("/{elder_id}/schedules/{schedule_id}", response_model=ScheduleResponse)
@router.patch("/{elder_id}/schedules/{schedule_id}", response_model=ScheduleResponse)
def update_schedule(
    schedule_id: int,
    payload: ScheduleUpdateRequest,
    elder: ElderProfile = Depends(get_elder_access),
    db: Session = Depends(get_db),
) -> ScheduleResponse:
    """Update a schedule independently (name, time, recurrence, dates, pause/resume)."""
    return update_elder_schedule(
        elder=elder, schedule_id=schedule_id, payload=payload, db=db
    )


@router.delete("/{elder_id}/schedules/{schedule_id}")
def delete_schedule(
    schedule_id: int,
    elder: ElderProfile = Depends(get_elder_access),
    db: Session = Depends(get_db),
) -> dict:
    """Delete a schedule independently without affecting other schedules."""
    return delete_elder_schedule(elder=elder, schedule_id=schedule_id, db=db)
