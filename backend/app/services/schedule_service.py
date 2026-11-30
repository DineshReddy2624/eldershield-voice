"""Schedule listing, creation, update, conflict detection, and deletion service."""

from datetime import date
from typing import List, Optional
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.core.time import get_elder_today_window_utc, utcnow
from app.models import (
    DailyCheckin,
    ElderProfile,
    Medicine,
    MedicineLog,
    MedicineStatus,
    RecurrenceType,
    Schedule,
    ScheduleKind,
)
from app.schemas.schedules import ScheduleCreateRequest, ScheduleResponse, ScheduleUpdateRequest
from app.services import events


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


def _date_ranges_overlap(
    rec_a: str,
    start_a: Optional[date],
    end_a: Optional[date],
    rec_b: str,
    start_b: Optional[date],
    end_b: Optional[date],
) -> bool:
    """Return True if two schedules can be active on at least one common calendar day."""
    if rec_a != RecurrenceType.DATE_RANGE.value or start_a is None or end_a is None:
        return True
    if rec_b != RecurrenceType.DATE_RANGE.value or start_b is None or end_b is None:
        return True
    return start_a <= end_b and start_b <= end_a


def _check_medicine_schedule_conflicts(
    *,
    elder_id: int,
    medicine_id: int,
    scheduled_time: str,
    recurrence_type: str,
    start_date: Optional[date],
    end_date: Optional[date],
    enabled: bool,
    confirm_overlap: bool,
    db: Session,
    exclude_schedule_id: Optional[int] = None,
) -> None:
    """Block exact duplicate medicine+time slots and warn on overlapping different-medicine times."""
    same_time_query = db.query(Schedule).filter(
        Schedule.elder_id == elder_id,
        Schedule.kind == ScheduleKind.MEDICINE,
        Schedule.scheduled_time == scheduled_time,
    )
    if exclude_schedule_id is not None:
        same_time_query = same_time_query.filter(Schedule.id != exclude_schedule_id)

    same_time_rows = same_time_query.all()
    for row in same_time_rows:
        if row.medicine_id == medicine_id:
            raise AppError(
                409,
                "DUPLICATE_SCHEDULE",
                f"This medicine is already scheduled at {scheduled_time}.",
            )

    if not enabled or confirm_overlap:
        return

    overlapping_med_ids = [
        row.medicine_id
        for row in same_time_rows
        if row.enabled
        and row.medicine_id is not None
        and _date_ranges_overlap(
            recurrence_type,
            start_date,
            end_date,
            row.recurrence_type or RecurrenceType.DAILY.value,
            row.start_date,
            row.end_date,
        )
    ]
    if overlapping_med_ids:
        med_names = [
            m.name
            for m in db.query(Medicine).filter(Medicine.id.in_(overlapping_med_ids)).all()
        ]
        joined = ", ".join(med_names) if med_names else "another medicine"
        raise AppError(
            409,
            "SCHEDULE_CONFLICT",
            f"{joined} is already scheduled at {scheduled_time}. Confirm overlap to schedule both at this time.",
        )


def _to_schedule_response(
    s: Schedule,
    *,
    med: Optional[Medicine] = None,
    log: Optional[MedicineLog] = None,
    checkin_status: Optional[str] = None,
) -> ScheduleResponse:
    """Map Schedule ORM row and optional Medicine/Log into ScheduleResponse."""
    rec_val = s.recurrence_type or RecurrenceType.DAILY.value
    try:
        rec_enum = RecurrenceType(rec_val)
    except ValueError:
        rec_enum = RecurrenceType.DAILY

    if s.kind == ScheduleKind.MEDICINE:
        return ScheduleResponse(
            id=s.id,
            elder_id=s.elder_id,
            kind=s.kind,
            medicine_id=s.medicine_id,
            medicine_name=med.name if med is not None else None,
            dosage_label=med.dosage_label if med is not None else None,
            scheduled_time=s.scheduled_time,
            timezone=s.timezone,
            enabled=s.enabled,
            recurrence_type=rec_enum,
            start_date=s.start_date,
            end_date=s.end_date,
            notes=s.notes,
            completed_at=s.completed_at,
            today_status=log.status.value if log is not None else "PENDING",
            active_log_id=log.id if log is not None else None,
            delivery_status=log.delivery_status if log is not None else "scheduled",
            response_method=log.response_method if log is not None else None,
            retry_count=log.retry_count if log is not None else 0,
            attempt_count=log.attempt_count if log is not None else 0,
            missed_count=log.missed_count if log is not None else 0,
            last_attempt_at=log.last_attempt_at if log is not None else None,
            displayed_at=log.displayed_at if log is not None else None,
            acknowledged_at=log.acknowledged_at if log is not None else None,
            delivery_event_id=log.delivery_event_id if log is not None else None,
            next_reminder_at=log.next_reminder_at if log is not None else None,
            deferred_until=log.deferred_until if log is not None else None,
            responded_at=log.responded_at if log is not None else None,
        )
    return ScheduleResponse(
        id=s.id,
        elder_id=s.elder_id,
        kind=s.kind,
        medicine_id=s.medicine_id,
        scheduled_time=s.scheduled_time,
        timezone=s.timezone,
        enabled=s.enabled,
        recurrence_type=rec_enum,
        start_date=s.start_date,
        end_date=s.end_date,
        notes=s.notes,
        completed_at=s.completed_at,
        today_status=checkin_status,
    )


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

    meds_by_id = {
        m.id: m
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
        med = meds_by_id.get(s.medicine_id) if s.medicine_id else None
        log = log_by_schedule.get(s.id) if s.kind == ScheduleKind.MEDICINE else None
        results.append(
            _to_schedule_response(
                s,
                med=med,
                log=log,
                checkin_status=checkin_status if s.kind == ScheduleKind.CHECKIN else None,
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

    rec_type = payload.recurrence_type.value
    req_start = payload.start_date if rec_type == RecurrenceType.DATE_RANGE.value else None
    req_end = payload.end_date if rec_type == RecurrenceType.DATE_RANGE.value else None
    req_notes = payload.notes.strip() if payload.notes and payload.notes.strip() else None

    if payload.kind == ScheduleKind.MEDICINE:
        assert resolved_medicine_id is not None
        _check_medicine_schedule_conflicts(
            elder_id=elder.id,
            medicine_id=resolved_medicine_id,
            scheduled_time=payload.scheduled_time,
            recurrence_type=rec_type,
            start_date=req_start,
            end_date=req_end,
            enabled=payload.enabled,
            confirm_overlap=payload.confirm_overlap,
            db=db,
        )
    else:
        existing_checkin = (
            db.query(Schedule)
            .filter(
                Schedule.elder_id == elder.id,
                Schedule.kind == ScheduleKind.CHECKIN,
                Schedule.scheduled_time == payload.scheduled_time,
            )
            .first()
        )
        if existing_checkin is not None:
            existing_checkin.timezone = validated_tz
            existing_checkin.enabled = payload.enabled
            db.commit()
            db.refresh(existing_checkin)
            events.publish(elder.id, "schedule_update", {"event": "updated", "schedule_id": existing_checkin.id})
            return _to_schedule_response(existing_checkin)

    schedule = Schedule(
        elder_id=elder.id,
        kind=payload.kind,
        medicine_id=resolved_medicine_id,
        scheduled_time=payload.scheduled_time,
        timezone=validated_tz,
        enabled=payload.enabled,
        recurrence_type=rec_type,
        start_date=req_start,
        end_date=req_end,
        notes=req_notes,
    )
    db.add(schedule)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        if payload.kind == ScheduleKind.MEDICINE:
            raise AppError(
                409,
                "DUPLICATE_SCHEDULE",
                f"This medicine is already scheduled at {payload.scheduled_time}.",
            )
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
            return _to_schedule_response(winner)
        raise
    db.refresh(schedule)
    med_obj = (
        db.query(Medicine).filter(Medicine.id == schedule.medicine_id).first()
        if schedule.medicine_id is not None
        else None
    )
    events.publish(elder.id, "schedule_update", {"event": "created", "schedule_id": schedule.id})
    return _to_schedule_response(schedule, med=med_obj)


def update_elder_schedule(
    elder: ElderProfile,
    schedule_id: int,
    payload: ScheduleUpdateRequest,
    db: Session,
) -> ScheduleResponse:
    """Update a single schedule independently without mutating unrelated medicines or schedules."""
    schedule = (
        db.query(Schedule)
        .filter(Schedule.id == schedule_id, Schedule.elder_id == elder.id)
        .first()
    )
    if schedule is None:
        raise AppError(404, "SCHEDULE_NOT_FOUND", "Schedule not found.")

    new_time = payload.scheduled_time or schedule.scheduled_time
    new_tz = (
        _ensure_valid_timezone(payload.timezone)
        if payload.timezone is not None
        else schedule.timezone
    )
    new_enabled = payload.enabled if payload.enabled is not None else schedule.enabled
    new_rec = (
        payload.recurrence_type.value
        if payload.recurrence_type is not None
        else (schedule.recurrence_type or RecurrenceType.DAILY.value)
    )
    if new_rec == RecurrenceType.DAILY.value:
        new_start = None
        new_end = None
        new_completed_at = None
    else:
        new_start = payload.start_date if payload.start_date is not None else schedule.start_date
        new_end = payload.end_date if payload.end_date is not None else schedule.end_date
        if new_start is None or new_end is None:
            raise AppError(
                422,
                "DATE_RANGE_REQUIRED",
                "start_date and end_date are required for DATE_RANGE schedules.",
            )
        if new_end < new_start:
            raise AppError(
                422,
                "INVALID_DATE_RANGE",
                "end_date must be on or after start_date.",
            )
        new_completed_at = None if new_enabled else schedule.completed_at

    med_obj: Optional[Medicine] = None
    if schedule.kind == ScheduleKind.MEDICINE and schedule.medicine_id is not None:
        _check_medicine_schedule_conflicts(
            elder_id=elder.id,
            medicine_id=schedule.medicine_id,
            scheduled_time=new_time,
            recurrence_type=new_rec,
            start_date=new_start,
            end_date=new_end,
            enabled=new_enabled,
            confirm_overlap=payload.confirm_overlap,
            db=db,
            exclude_schedule_id=schedule.id,
        )
        med_obj = db.query(Medicine).filter(Medicine.id == schedule.medicine_id).first()
        if med_obj is not None:
            if payload.medicine_name is not None and payload.medicine_name.strip():
                med_obj.name = payload.medicine_name.strip()
            if payload.dosage_label is not None:
                med_obj.dosage_label = payload.dosage_label.strip()

    time_changed = new_time != schedule.scheduled_time
    disabled_now = (not new_enabled) and schedule.enabled
    if time_changed or disabled_now:
        (
            db.query(MedicineLog)
            .filter(
                MedicineLog.schedule_id == schedule.id,
                MedicineLog.status.in_([MedicineStatus.PENDING, MedicineStatus.LATER]),
            )
            .delete(synchronize_session=False)
        )

    schedule.scheduled_time = new_time
    schedule.timezone = new_tz
    schedule.enabled = new_enabled
    schedule.recurrence_type = new_rec
    schedule.start_date = new_start
    schedule.end_date = new_end
    schedule.completed_at = new_completed_at
    if payload.notes is not None:
        schedule.notes = payload.notes.strip() or None

    db.commit()
    db.refresh(schedule)
    if med_obj is not None:
        db.refresh(med_obj)
    events.publish(elder.id, "schedule_update", {"event": "updated", "schedule_id": schedule.id})
    return _to_schedule_response(schedule, med=med_obj)


def delete_elder_schedule(elder: ElderProfile, schedule_id: int, db: Session) -> dict:
    """Delete a schedule and its unresponded pending/later reminders without affecting other schedules."""
    schedule = (
        db.query(Schedule)
        .filter(Schedule.id == schedule_id, Schedule.elder_id == elder.id)
        .first()
    )
    if schedule is None:
        raise AppError(404, "SCHEDULE_NOT_FOUND", "Schedule not found.")

    (
        db.query(MedicineLog)
        .filter(
            MedicineLog.schedule_id == schedule.id,
            MedicineLog.status.in_([MedicineStatus.PENDING, MedicineStatus.LATER]),
        )
        .delete(synchronize_session=False)
    )
    db.delete(schedule)
    db.commit()
    events.publish(elder.id, "schedule_update", {"event": "deleted", "schedule_id": schedule_id})
    return {"deleted": True, "schedule_id": schedule_id}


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
