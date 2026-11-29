"""Schedule listing and creation service with timezone and ownership validation."""

from typing import List
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.core.time import get_elder_today_window_utc, utcnow
from app.models import DailyCheckin, ElderProfile, Medicine, MedicineLog, Schedule, ScheduleKind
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
    """Return all schedules configured for an elder with per-schedule today status."""
    schedules = (
        db.query(Schedule)
        .filter(Schedule.elder_id == elder.id)
        .order_by(Schedule.scheduled_time.asc(), Schedule.id.asc())
        .all()
    )
    local_today, day_start_utc, day_end_utc = get_elder_today_window_utc(
        elder.timezone, now_utc=utcnow()
    )
    today_logs = (
        db.query(MedicineLog)
        .filter(
            MedicineLog.elder_id == elder.id,
            MedicineLog.scheduled_for >= day_start_utc,
            MedicineLog.scheduled_for < day_end_utc,
        )
        .order_by(MedicineLog.scheduled_for.desc(), MedicineLog.id.desc())
        .all()
    )
    log_by_schedule: dict[int, MedicineLog] = {}
    for log in today_logs:
        if log.schedule_id not in log_by_schedule:
            log_by_schedule[log.schedule_id] = log

    med_names = {
        m.id: m.name
        for m in db.query(Medicine).filter(Medicine.elder_id == elder.id).all()
    }
    checkin = (
        db.query(DailyCheckin)
        .filter(
            DailyCheckin.elder_id == elder.id,
            DailyCheckin.scheduled_for >= day_start_utc,
            DailyCheckin.scheduled_for < day_end_utc,
        )
        .order_by(DailyCheckin.scheduled_for.desc(), DailyCheckin.id.desc())
        .first()
    )
    checkin_status = checkin.status.value if checkin is not None else "PENDING"

    results: List[ScheduleResponse] = []
    for s in schedules:
        if s.kind == ScheduleKind.MEDICINE:
            log = log_by_schedule.get(s.id)
            results.append(
                ScheduleResponse(
                    id=s.id,
                    elder_id=s.elder_id,
                    kind=s.kind,
                    medicine_id=s.medicine_id,
                    medicine_name=med_names.get(s.medicine_id) if s.medicine_id else None,
                    scheduled_time=s.scheduled_time,
                    timezone=s.timezone,
                    enabled=s.enabled,
                    today_status=log.status.value if log is not None else "PENDING",
                    active_log_id=log.id if log is not None else None,
                    delivery_status=log.delivery_status if log is not None else "scheduled",
                    response_method=log.response_method if log is not None else None,
                    retry_count=log.retry_count if log is not None else 0,
                    deferred_until=log.deferred_until if log is not None else None,
                    responded_at=log.responded_at if log is not None else None,
                )
            )
        else:
            results.append(
                ScheduleResponse(
                    id=s.id,
                    elder_id=s.elder_id,
                    kind=s.kind,
                    medicine_id=s.medicine_id,
                    scheduled_time=s.scheduled_time,
                    timezone=s.timezone,
                    enabled=s.enabled,
                    today_status=checkin_status,
                )
            )
    return results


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
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        winner = (
            db.query(Schedule)
            .filter(
                Schedule.elder_id == elder.id,
                Schedule.kind == payload.kind,
                Schedule.medicine_id == resolved_medicine_id,
                Schedule.scheduled_time == payload.scheduled_time,
            )
            .first()
        )
        if winner is not None:
            return ScheduleResponse.model_validate(winner)
        raise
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
