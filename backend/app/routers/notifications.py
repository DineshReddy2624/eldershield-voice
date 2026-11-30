"""Authorized Adult notification history and read-state endpoints."""

from typing import List, Optional

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.core.deps import get_optional_elder_device
from app.core.exceptions import AppError
from app.core.time import UTCBaseModel, UTCDatetime
from app.database.session import get_db
from app.models import ElderDevice, User
from app.services import adult_notification_service
from app.services.elder_service import authorize_elder_access, get_optional_current_user

router = APIRouter(prefix="/api/elders", tags=["Notifications"])


def _reject_elder_device(device: Optional[ElderDevice]) -> None:
    if device is not None:
        raise AppError(403, "ADULT_ONLY", "Elder devices cannot access Adult notifications.")


class AdultNotificationOut(UTCBaseModel):
    id: int
    elder_id: int
    medicine_log_id: Optional[int] = None
    schedule_id: Optional[int] = None
    event_type: str
    elder_name: str
    medicine_name: Optional[str] = None
    original_transcript: Optional[str] = None
    elder_language: str
    translated_message: str
    adult_language: str
    translation_available: bool
    detected_intent: Optional[str] = None
    medicine_status: Optional[str] = None
    next_reminder_at: Optional[UTCDatetime] = None
    is_read: bool
    created_at: UTCDatetime


class AdultNotificationListOut(BaseModel):
    items: List[AdultNotificationOut]
    unread_count: int


@router.get("/{elder_id}/notifications", response_model=AdultNotificationListOut)
def get_elder_notifications(
    elder_id: int,
    limit: int = Query(default=50, ge=1, le=100),
    user: Optional[User] = Depends(get_optional_current_user),
    device: Optional[ElderDevice] = Depends(get_optional_elder_device),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AdultNotificationListOut:
    """List translated notifications for the authorized Adult caregiver's elder."""
    _reject_elder_device(device)
    authorize_elder_access(elder_id=elder_id, user=user, db=db, settings=settings)
    rows = adult_notification_service.list_adult_notifications(db=db, elder_id=elder_id, limit=limit)
    unread = sum(1 for r in rows if not r.is_read)
    return AdultNotificationListOut(
        items=[AdultNotificationOut.model_validate(r, from_attributes=True) for r in rows],
        unread_count=unread,
    )


@router.post("/{elder_id}/notifications/{notification_id}/read", response_model=AdultNotificationOut)
def read_elder_notification(
    elder_id: int,
    notification_id: int,
    user: Optional[User] = Depends(get_optional_current_user),
    device: Optional[ElderDevice] = Depends(get_optional_elder_device),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AdultNotificationOut:
    """Mark a single Adult notification as read."""
    _reject_elder_device(device)
    authorize_elder_access(elder_id=elder_id, user=user, db=db, settings=settings)
    notif = adult_notification_service.mark_notification_read(
        db=db, elder_id=elder_id, notification_id=notification_id
    )
    if notif is None:
        raise AppError(404, "NOTIFICATION_NOT_FOUND", "Notification not found.")
    return AdultNotificationOut.model_validate(notif, from_attributes=True)


@router.post("/{elder_id}/notifications/read-all")
def read_all_elder_notifications(
    elder_id: int,
    user: Optional[User] = Depends(get_optional_current_user),
    device: Optional[ElderDevice] = Depends(get_optional_elder_device),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    """Mark all Adult notifications for this elder as read."""
    _reject_elder_device(device)
    authorize_elder_access(elder_id=elder_id, user=user, db=db, settings=settings)
    updated = adult_notification_service.mark_all_notifications_read(db=db, elder_id=elder_id)
    return {"updated": updated}
