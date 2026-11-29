"""Medicine listing and reminder response endpoints."""

from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.core.deps import get_optional_elder_device
from app.core.exceptions import AppError
from app.database.session import get_db
from app.models import ElderDevice, User
from app.schemas.medicine import (
    MedicineDeliveryUpdateRequest,
    MedicineListResponse,
    MedicineRespondRequest,
    MedicineRespondResponse,
)
from app.services.elder_service import (
    get_optional_current_user,
    resolve_query_elder_access,
)
from app.services.medicine_service import (
    list_medicines_with_today_status,
    respond_to_medicine_log,
    update_medicine_delivery_status,
)

router = APIRouter(prefix="/api/medicines", tags=["Medicine"])


@router.get("", response_model=MedicineListResponse)
def get_medicines(
    elder_id: Optional[int] = Query(default=None, ge=1),
    user: Optional[User] = Depends(get_optional_current_user),
    device: Optional[ElderDevice] = Depends(get_optional_elder_device),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> MedicineListResponse:
    """List medicines and today's reminder status in the elder's timezone."""
    elder = resolve_query_elder_access(
        elder_id=elder_id, user=user, db=db, settings=settings, device=device
    )
    return list_medicines_with_today_status(elder=elder, db=db)


@router.post("/{log_id}/respond", response_model=MedicineRespondResponse)
def respond_to_medicine(
    log_id: int,
    payload: MedicineRespondRequest,
    user: Optional[User] = Depends(get_optional_current_user),
    device: Optional[ElderDevice] = Depends(get_optional_elder_device),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> MedicineRespondResponse:
    """Record TAKEN or LATER for a medicine reminder log."""
    if payload.medicine_log_id is not None and payload.medicine_log_id != log_id:
        raise AppError(
            422,
            "MEDICINE_LOG_MISMATCH",
            "Path log_id does not match payload medicine_log_id.",
        )
    return respond_to_medicine_log(
        db=db,
        log_id=log_id,
        action=payload.action,
        user=user,
        settings=settings,
        device=device,
        response_method=payload.response_method,
    )


@router.post("/{log_id}/delivery", response_model=MedicineRespondResponse)
def report_medicine_delivery(
    log_id: int,
    payload: MedicineDeliveryUpdateRequest,
    user: Optional[User] = Depends(get_optional_current_user),
    device: Optional[ElderDevice] = Depends(get_optional_elder_device),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> MedicineRespondResponse:
    """Report active-session delivery and speech status for a medicine reminder."""
    return update_medicine_delivery_status(
        db=db,
        log_id=log_id,
        delivery_status=payload.delivery_status,
        user=user,
        settings=settings,
        device=device,
    )
