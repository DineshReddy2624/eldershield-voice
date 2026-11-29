"""Schedule listing and creation service with timezone and ownership validation."""

from typing import List
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.models import ElderProfile, Medicine, Schedule, ScheduleKind
from app.schemas.schedules import ScheduleCreateRequest, ScheduleResponse


def _ensure_valid_timezone(tz_name: str) -> str:
    """Validate IANA timezone string using zoneinfo."""
    cleaned = tz_name.strip()
    try:
        ZoneInfo(cleaned)
    except (ZoneInfoNotFoundError, KeyError, ValueError) as exc:
        raise AppError(
            422,
            "INVALID_TIMEZONE",
            f"Unknown timezone '{cleaned}'.",
        ) from exc
    return cleaned


def list_elder_schedules(elder: ElderProfile, db: Session) -> List[ScheduleResponse]:
    """Return all schedules configured for an elder."""
    schedules = (
        db.query(Schedule)
        .filter(Schedule.elder_id == elder.id)
        .order_by(Schedule.scheduled_time.asc(), Schedule.id.asc())
        .all()
    )
    return [ScheduleResponse.model_validate(s) for s in schedules]


def create_elder_schedule(
    elder: ElderProfile, payload: ScheduleCreateRequest, db: Session
) -> ScheduleResponse:
    """Create a MEDICINE or CHECKIN schedule after validating timezone and medicine ownership."""
    validated_tz = _ensure_valid_timezone(payload.timezone)

    if payload.kind == ScheduleKind.MEDICINE:
        if payload.medicine_id is None:
            raise AppError(
                422,
                "MEDICINE_ID_REQUIRED",
                "medicine_id is required for MEDICINE schedules.",
            )
        medicine = (
            db.query(Medicine).filter(Medicine.id == payload.medicine_id).first()
        )
        if medicine is None:
            raise AppError(404, "MEDICINE_NOT_FOUND", "Medicine not found.")
        if medicine.elder_id != elder.id:
            raise AppError(
                400,
                "MEDICINE_ELDER_MISMATCH",
                "Medicine does not belong to the specified elder.",
            )
    elif payload.medicine_id is not None:
        raise AppError(
            422,
            "MEDICINE_ID_FORBIDDEN",
            "medicine_id must be omitted for CHECKIN schedules.",
        )

    schedule = Schedule(
        elder_id=elder.id,
        kind=payload.kind,
        medicine_id=payload.medicine_id,
        scheduled_time=payload.scheduled_time,
        timezone=validated_tz,
        enabled=payload.enabled,
    )
    db.add(schedule)
    db.commit()
    db.refresh(schedule)
    return ScheduleResponse.model_validate(schedule)
