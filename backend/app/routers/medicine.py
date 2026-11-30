"""Medicine listing and reminder response endpoints."""

from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.core.deps import get_current_adult, get_optional_elder_device
from app.core.exceptions import AppError
from app.core.time import utcnow
from app.database.session import get_db
from app.models import ElderDevice, ElderProfile, Medicine, MedicineLog, User
from app.schemas.medicine import (
    MedicineCreateRequest,
    MedicineDeliveryUpdateRequest,
    MedicineListResponse,
    MedicineRespondRequest,
    MedicineRespondResponse,
    MedicineResponse,
    MedicineUpdateRequest,
)
from app.services import adult_notification_service
from app.services.elder_service import (
    get_optional_current_user,
    resolve_query_elder_access,
)
from app.services.medicine_service import (
    create_medicine_for_elder,
    delete_medicine_for_elder,
    list_medicines_with_today_status,
    respond_to_medicine_by_id,
    respond_to_medicine_log,
    update_medicine_delivery_status,
    update_medicine_for_elder,
)

router = APIRouter(prefix="/api/medicines", tags=["Medicine"])


@router.post("", response_model=MedicineResponse, status_code=201)
def create_medicine(
    payload: MedicineCreateRequest,
    user: Optional[User] = Depends(get_optional_current_user),
    device: Optional[ElderDevice] = Depends(get_optional_elder_device),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> MedicineResponse:
    """Create a medicine entry for an elder."""
    elder = resolve_query_elder_access(
        elder_id=payload.elder_id,
        user=user,
        db=db,
        settings=settings,
        device=device,
    )
    return create_medicine_for_elder(db=db, elder=elder, payload=payload)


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


@router.put("/{medicine_id}", response_model=MedicineResponse)
def update_medicine(
    medicine_id: int,
    payload: MedicineUpdateRequest,
    adult: User = Depends(get_current_adult),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> MedicineResponse:
    """Update an existing scheduled medicine (Adult only)."""
    return update_medicine_for_elder(
        db=db, medicine_id=medicine_id, payload=payload, adult=adult, settings=settings
    )


@router.delete("/{medicine_id}")
def delete_medicine(
    medicine_id: int,
    adult: User = Depends(get_current_adult),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict:
    """Delete an existing medicine and its linked schedules/logs (Adult only)."""
    delete_medicine_for_elder(
        db=db, medicine_id=medicine_id, adult=adult, settings=settings
    )
    return {"ok": True, "deleted_medicine_id": medicine_id}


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
    res = respond_to_medicine_log(
        db=db,
        log_id=log_id,
        action=payload.action,
        user=user,
        settings=settings,
        device=device,
        response_method=payload.response_method,
    )
    if payload.action in ("TAKEN", "LATER"):
        log_row = db.query(MedicineLog).filter(MedicineLog.id == log_id).first()
        if log_row is not None:
            elder = db.query(ElderProfile).filter(ElderProfile.id == log_row.elder_id).first()
            med = db.query(Medicine).filter(Medicine.id == log_row.medicine_id).first()
            if elder is not None and med is not None:
                adult_notification_service.emit_adult_notification(
                    db=db,
                    elder=elder,
                    event_type="MEDICINE_TAKEN" if payload.action == "TAKEN" else "MEDICINE_LATER",
                    medicine_log_id=log_row.id,
                    medicine_name=med.name,
                    original_transcript=payload.action,
                    detected_intent=payload.action,
                    medicine_status=res.status.value,
                    next_reminder_minutes=settings.medicine_followup_min if payload.action == "LATER" else None,
                    dedupe_key=(
                        f"med-taken-{log_row.id}"
                        if payload.action == "TAKEN"
                        else f"med-later-{log_row.id}-{int(utcnow().timestamp() // 60)}"
                    ),
                )
    return res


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


@router.post("/by-medicine/{medicine_id}/respond", response_model=MedicineRespondResponse)
def respond_to_medicine_directly(
    medicine_id: int,
    payload: MedicineRespondRequest,
    user: Optional[User] = Depends(get_optional_current_user),
    device: Optional[ElderDevice] = Depends(get_optional_elder_device),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> MedicineRespondResponse:
    """Record TAKEN or LATER directly by medicine_id (creating today's log if needed)."""
    return respond_to_medicine_by_id(
        db=db,
        medicine_id=medicine_id,
        action=payload.action,
        user=user,
        settings=settings,
        device=device,
    )


@router.post("/by-medicine/{medicine_id}/respond", response_model=MedicineRespondResponse)
def respond_to_medicine_directly(
    medicine_id: int,
    payload: MedicineRespondRequest,
    user: Optional[User] = Depends(get_optional_current_user),
    device: Optional[ElderDevice] = Depends(get_optional_elder_device),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> MedicineRespondResponse:
    """Record TAKEN or LATER directly by medicine_id (creating today's log if needed)."""
    return respond_to_medicine_by_id(
        db=db,
        medicine_id=medicine_id,
        action=payload.action,
        user=user,
        settings=settings,
        device=device,
    )
