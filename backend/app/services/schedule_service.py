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

    resolved_medicine_id = payload.medicine_id
    if payload.kind == ScheduleKind.MEDICINE:
        if resolved_medicine_id is None:
            med_name = (payload.medicine_name or "").strip()
            if not med_name:
                raise AppError(
                    422,
                    "MEDICINE_ID_REQUIRED",
                    "medicine_id or medicine_name is required for MEDICINE schedules.",
                )
            existing_med = (
                db.query(Medicine)
                .filter(Medicine.elder_id == elder.id, Medicine.name == med_name)
                .first()
            )
            if existing_med is None:
                existing_med = Medicine(
                    elder_id=elder.id,
                    name=med_name,
                    dosage_label=payload.dosage_label.strip(),
                    active=True,
                )
                db.add(existing_med)
                db.flush()
            resolved_medicine_id = existing_med.id
        else:
            medicine = (
                db.query(Medicine).filter(Medicine.id == resolved_medicine_id).first()
            )
            if medicine is None:
                raise AppError(404, "MEDICINE_NOT_FOUND", "Medicine not found.")
            if medicine.elder_id != elder.id:
                raise AppError(
                    400,
                    "MEDICINE_ELDER_MISMATCH",
                    "Medicine does not belong to the specified elder.",
                )
    elif resolved_medicine_id is not None:
        raise AppError(
            422,
            "MEDICINE_ID_FORBIDDEN",
            "medicine_id must be omitted for CHECKIN schedules.",
        )

    existing_schedule = (
        db.query(Schedule)
        .filter(
            Schedule.elder_id == elder.id,
            Schedule.kind == payload.kind,
            Schedule.medicine_id == resolved_medicine_id,
            Schedule.scheduled_time == payload.scheduled_time,
        )
        .first()
    )
    if existing_schedule is not None:
        existing_schedule.timezone = validated_tz
        existing_schedule.enabled = payload.enabled
        db.commit()
        db.refresh(existing_schedule)
        return ScheduleResponse.model_validate(existing_schedule)

    schedule = Schedule(
        elder_id=elder.id,
        kind=payload.kind,
        medicine_id=resolved_medicine_id,
        scheduled_time=payload.scheduled_time,
        timezone=validated_tz,
        enabled=payload.enabled,
    )
    db.add(schedule)
    db.commit()
    db.refresh(schedule)
    return ScheduleResponse.model_validate(schedule)


def deduplicate_schedules(db: Session) -> int:
    """Safely remove accidental duplicate Schedule rows while keeping the earliest one."""
    all_rows = db.query(Schedule).order_by(Schedule.id.asc()).all()
    seen: set[tuple] = set()
    removed = 0
    for row in all_rows:
        key = (row.elder_id, row.kind, row.medicine_id, row.scheduled_time)
        if key in seen:
            db.delete(row)
            removed += 1
        else:
            seen.add(key)
    if removed:
        db.commit()
    return removed
