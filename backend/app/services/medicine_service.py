"""Medicine listing, scheduled prompt creation, retry/miss progression, and response service."""

from datetime import datetime, timedelta
from typing import Dict, List, Optional

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.core.exceptions import AppError
from app.core.time import (
    combine_local_slot_to_utc,
    ensure_utc,
    format_utc_iso,
    get_elder_today_window_utc,
    utcnow,
)
from app.models import (
    ElderProfile,
    Medicine,
    MedicineLog,
    MedicineStatus,
    Schedule,
    ScheduleKind,
    User,
)
from app.schemas.medicine import (
    MedicineListResponse,
    MedicineRespondResponse,
    MedicineResponse,
)
from app.services import events
from app.services.elder_service import authorize_elder_access
from app.services.notification import DemoNotificationAdapter


def list_medicines_with_today_status(
    elder: ElderProfile,
    db: Session,
    now_utc: Optional[datetime] = None,
) -> MedicineListResponse:
    """List an elder's medicines with today's status computed in the elder's timezone."""
    local_today, day_start_utc, day_end_utc = get_elder_today_window_utc(
        elder.timezone, now_utc=now_utc
    )

    medicines = (
        db.query(Medicine)
        .filter(Medicine.elder_id == elder.id)
        .order_by(Medicine.id.asc())
        .all()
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
    log_by_medicine: Dict[int, MedicineLog] = {}
    for log in today_logs:
        existing = log_by_medicine.get(log.medicine_id)
        if existing is None or (
            existing.status == MedicineStatus.TAKEN
            and log.status != MedicineStatus.TAKEN
        ):
            log_by_medicine[log.medicine_id] = log

    enabled_schedules = (
        db.query(Schedule)
        .filter(
            Schedule.elder_id == elder.id,
            Schedule.kind == ScheduleKind.MEDICINE,
            Schedule.enabled.is_(True),
        )
        .order_by(Schedule.scheduled_time.asc(), Schedule.id.asc())
        .all()
    )
    schedule_by_medicine: Dict[int, Schedule] = {}
    for sched in enabled_schedules:
        if sched.medicine_id is not None and sched.medicine_id not in schedule_by_medicine:
            schedule_by_medicine[sched.medicine_id] = sched

    items: List[MedicineResponse] = []
    for med in medicines:
        log = log_by_medicine.get(med.id)
        if log is not None:
            items.append(
                MedicineResponse(
                    id=med.id,
                    elder_id=med.elder_id,
                    name=med.name,
                    dosage_label=med.dosage_label,
                    instructions=med.instructions,
                    active=med.active,
                    today_status=log.status,
                    active_log_id=log.id,
                    delivery_status=log.delivery_status,
                    response_method=log.response_method,
                    retry_count=log.retry_count,
                    triggered_at=log.triggered_at,
                    deferred_until=log.deferred_until,
                    scheduled_for=log.scheduled_for,
                    next_reminder_at=log.next_reminder_at,
                    responded_at=log.responded_at,
                )
            )
        elif med.id in schedule_by_medicine:
            sched = schedule_by_medicine[med.id]
            slot_utc = combine_local_slot_to_utc(
                local_today, sched.scheduled_time, sched.timezone
            )
            items.append(
                MedicineResponse(
                    id=med.id,
                    elder_id=med.elder_id,
                    name=med.name,
                    dosage_label=med.dosage_label,
                    instructions=med.instructions,
                    active=med.active,
                    today_status=MedicineStatus.PENDING,
                    scheduled_for=slot_utc,
                )
            )
        else:
            items.append(
                MedicineResponse(
                    id=med.id,
                    elder_id=med.elder_id,
                    name=med.name,
                    dosage_label=med.dosage_label,
                    instructions=med.instructions,
                    active=med.active,
                    today_status=None,
                )
            )

    return MedicineListResponse(elder_id=elder.id, items=items)


def _to_respond_schema(log: MedicineLog) -> MedicineRespondResponse:
    return MedicineRespondResponse(
        medicine_log_id=log.id,
        medicine_id=log.medicine_id,
        elder_id=log.elder_id,
        status=log.status,
        delivery_status=log.delivery_status,
        response_method=log.response_method,
        responded_at=log.responded_at,
        deferred_until=log.deferred_until,
        next_reminder_at=log.next_reminder_at,
        retry_count=log.retry_count,
    )


def respond_to_medicine_log(
    db: Session,
    log_id: int,
    action: str,
    user: Optional[User],
    settings: Settings,
    expected_elder_id: Optional[int] = None,
    now: Optional[datetime] = None,
    device: Optional[object] = None,
    defer_minutes: Optional[int] = None,
    response_method: str = "touch",
) -> MedicineRespondResponse:
    """Record TAKEN or LATER on a medicine reminder log with idempotency and closed-prompt guard."""
    log = db.query(MedicineLog).filter(MedicineLog.id == log_id).first()
    if log is None:
        raise AppError(404, "MEDICINE_LOG_NOT_FOUND", "Medicine reminder log not found.")

    authorize_elder_access(
        elder_id=log.elder_id, user=user, db=db, settings=settings, device=device
    )
    if expected_elder_id is not None and log.elder_id != expected_elder_id:
        raise AppError(
            422,
            "ELDER_MISMATCH",
            "Medicine reminder does not belong to the specified elder.",
        )

    if log.status == MedicineStatus.MISSED_UNCONFIRMED:
        raise AppError(
            409,
            "PROMPT_CLOSED",
            "Medicine reminder prompt is closed and can no longer be answered.",
        )

    current_time = ensure_utc(now) if now is not None else utcnow()

    if action == "TAKEN":
        if log.status == MedicineStatus.TAKEN:
            return _to_respond_schema(log)

        updated = (
            db.query(MedicineLog)
            .filter(
                MedicineLog.id == log.id,
                MedicineLog.status.in_(
                    [MedicineStatus.PENDING, MedicineStatus.LATER, MedicineStatus.DELAYED]
                ),
            )
            .update(
                {
                    "status": MedicineStatus.TAKEN,
                    "delivery_status": "acknowledged",
                    "response_method": response_method,
                    "responded_at": current_time,
                    "next_reminder_at": None,
                },
                synchronize_session=False,
            )
        )
        if updated == 0:
            db.rollback()
            refreshed = db.query(MedicineLog).filter(MedicineLog.id == log.id).first()
            if refreshed is not None and refreshed.status == MedicineStatus.TAKEN:
                return _to_respond_schema(refreshed)
            raise AppError(
                409,
                "PROMPT_CLOSED",
                "Medicine reminder prompt is closed and can no longer be answered.",
            )

        db.commit()
        db.expire(log)
        db.refresh(log)
        events.publish(
            log.elder_id,
            "medicine_update",
            {
                "event": "taken",
                "medicine_log_id": log.id,
                "medicine_id": log.medicine_id,
                "status": log.status.value,
                "responded_at": format_utc_iso(log.responded_at or current_time),
            },
        )
        return _to_respond_schema(log)

    if action == "LATER":
        if log.status == MedicineStatus.TAKEN:
            raise AppError(
                409,
                "PROMPT_CLOSED",
                "Medicine dose has already been marked as taken.",
            )

        defer_mins = defer_minutes if defer_minutes is not None else settings.medicine_later_min
        defer_until = current_time + timedelta(minutes=defer_mins)
        updated = (
            db.query(MedicineLog)
            .filter(
                MedicineLog.id == log.id,
                MedicineLog.status.in_(
                    [MedicineStatus.PENDING, MedicineStatus.LATER, MedicineStatus.DELAYED]
                ),
            )
            .update(
                {
                    "status": MedicineStatus.LATER,
                    "delivery_status": "deferred",
                    "response_method": response_method,
                    "responded_at": current_time,
                    "deferred_until": defer_until,
                    "next_reminder_at": defer_until,
                },
                synchronize_session=False,
            )
        )
        if updated == 0:
            db.rollback()
            raise AppError(
                409,
                "PROMPT_CLOSED",
                "Medicine reminder prompt is closed and can no longer be answered.",
            )

        db.commit()
        db.expire(log)
        db.refresh(log)
        events.publish(
            log.elder_id,
            "medicine_update",
            {
                "event": "later",
                "medicine_log_id": log.id,
                "medicine_id": log.medicine_id,
                "status": log.status.value,
                "next_reminder_at": format_utc_iso(defer_until),
            },
        )
        return _to_respond_schema(log)

    raise AppError(422, "INVALID_ACTION", "Unsupported medicine action.")


def update_medicine_delivery_status(
    *,
    db: Session,
    log_id: int,
    delivery_status: str,
    user: Optional[User],
    settings: Settings,
    device: Optional[object] = None,
) -> MedicineRespondResponse:
    """Record active Elder session delivery/speech telemetry on a MedicineLog."""
    log = db.query(MedicineLog).filter(MedicineLog.id == log_id).first()
    if log is None:
        raise AppError(404, "MEDICINE_LOG_NOT_FOUND", "Medicine reminder log not found.")

    authorize_elder_access(
        elder_id=log.elder_id, user=user, db=db, settings=settings, device=device
    )
    log.delivery_status = delivery_status
    if log.triggered_at is None:
        log.triggered_at = utcnow()
    db.commit()
    db.refresh(log)
    events.publish(
        log.elder_id,
        "medicine_update",
        {
            "event": "delivery",
            "medicine_log_id": log.id,
            "medicine_id": log.medicine_id,
            "delivery_status": delivery_status,
            "status": log.status.value,
        },
    )
    return _to_respond_schema(log)


def tick(
    db: Session,
    now: Optional[datetime] = None,
    settings: Optional[Settings] = None,
) -> List[int]:
    """
    Advance due medicine reminders and schedule prompts using atomic DB updates.

    - LATER reminders whose `next_reminder_at` arrived transition back to PENDING.
    - PENDING prompts unanswered within MEDICINE_NO_RESPONSE_SEC retry once (`retry_count=1`),
      then mark MISSED_UNCONFIRMED with a simulated family alert.
    - Enabled MEDICINE schedules due today create idempotent PENDING logs.
    """
    current_time = ensure_utc(now) if now is not None else utcnow()
    active_settings = settings or get_settings()
    adapter = DemoNotificationAdapter()
    touched_ids: List[int] = []
    re_prompted_ids: set[int] = set()

    # 1. Re-prompt due LATER logs
    due_later = (
        db.query(MedicineLog.id, MedicineLog.elder_id, MedicineLog.medicine_id)
        .filter(
            MedicineLog.status == MedicineStatus.LATER,
            MedicineLog.next_reminder_at.is_not(None),
            MedicineLog.next_reminder_at <= current_time,
        )
        .order_by(MedicineLog.next_reminder_at.asc(), MedicineLog.id.asc())
        .all()
    )
    for log_id, elder_id, medicine_id in due_later:
        new_deadline = current_time + timedelta(
            seconds=active_settings.medicine_no_response_sec
        )
        claimed = (
            db.query(MedicineLog)
            .filter(
                MedicineLog.id == log_id,
                MedicineLog.status == MedicineStatus.LATER,
                MedicineLog.next_reminder_at.is_not(None),
                MedicineLog.next_reminder_at <= current_time,
            )
            .update(
                {
                    "status": MedicineStatus.PENDING,
                    "retry_count": 0,
                    "next_reminder_at": new_deadline,
                    "delivery_status": "triggered",
                    "triggered_at": current_time,
                    "deferred_until": None,
                },
                synchronize_session=False,
            )
        )
        if claimed != 1:
            db.rollback()
            continue
        db.commit()
        re_prompted_ids.add(log_id)
        touched_ids.append(log_id)
        events.publish(
            elder_id,
            "medicine_update",
            {
                "event": "reminder",
                "medicine_log_id": log_id,
                "medicine_id": medicine_id,
                "status": MedicineStatus.PENDING.value,
                "reason": "LATER_DUE",
            },
        )

    # 2. Retry or close overdue PENDING logs
    due_pending = (
        db.query(
            MedicineLog.id,
            MedicineLog.elder_id,
            MedicineLog.medicine_id,
            MedicineLog.retry_count,
        )
        .filter(
            MedicineLog.status == MedicineStatus.PENDING,
            MedicineLog.next_reminder_at.is_not(None),
            MedicineLog.next_reminder_at <= current_time,
        )
        .order_by(MedicineLog.next_reminder_at.asc(), MedicineLog.id.asc())
        .all()
    )
    for log_id, elder_id, medicine_id, retry_cnt in due_pending:
        if log_id in re_prompted_ids:
            continue
        if retry_cnt == 0:
            retry_deadline = current_time + timedelta(
                seconds=active_settings.medicine_no_response_sec
            )
            claimed = (
                db.query(MedicineLog)
                .filter(
                    MedicineLog.id == log_id,
                    MedicineLog.status == MedicineStatus.PENDING,
                    MedicineLog.retry_count == 0,
                    MedicineLog.next_reminder_at.is_not(None),
                    MedicineLog.next_reminder_at <= current_time,
                )
                .update(
                    {
                        "retry_count": 1,
                        "next_reminder_at": retry_deadline,
                        "delivery_status": "triggered",
                        "triggered_at": current_time,
                    },
                    synchronize_session=False,
                )
            )
            if claimed != 1:
                db.rollback()
                continue
            db.commit()
            touched_ids.append(log_id)
            events.publish(
                elder_id,
                "medicine_update",
                {
                    "event": "reminder",
                    "medicine_log_id": log_id,
                    "medicine_id": medicine_id,
                    "status": MedicineStatus.PENDING.value,
                    "retry_count": 1,
                },
            )
        else:
            try:
                claimed = (
                    db.query(MedicineLog)
                    .filter(
                        MedicineLog.id == log_id,
                        MedicineLog.status == MedicineStatus.PENDING,
                        MedicineLog.retry_count >= 1,
                        MedicineLog.next_reminder_at.is_not(None),
                        MedicineLog.next_reminder_at <= current_time,
                    )
                    .update(
                        {
                            "status": MedicineStatus.MISSED_UNCONFIRMED,
                            "next_reminder_at": None,
                            "delivery_status": "missed",
                        },
                        synchronize_session=False,
                    )
                )
                if claimed != 1:
                    db.rollback()
                    continue

                adapter.send_family_alert(
                    db=db,
                    elder_id=elder_id,
                    event_type="medicine_update",
                    message="Medicine reminder missed or unconfirmed (simulated)",
                    provider_reference=f"demo-med-missed-{log_id}",
                    extra_payload={
                        "event": "missed",
                        "medicine_log_id": log_id,
                        "medicine_id": medicine_id,
                        "status": MedicineStatus.MISSED_UNCONFIRMED.value,
                    },
                    now=current_time,
                )
                db.commit()
                touched_ids.append(log_id)
            except Exception:
                db.rollback()
                raise

    # 3. Create newly due logs for enabled MEDICINE schedules
    schedule_pairs = (
        db.query(Schedule, Medicine)
        .join(Medicine, Medicine.id == Schedule.medicine_id)
        .filter(
            Schedule.kind == ScheduleKind.MEDICINE,
            Schedule.enabled.is_(True),
            Schedule.medicine_id.is_not(None),
            Medicine.active.is_(True),
        )
        .order_by(Schedule.id.asc())
        .all()
    )
    for sched, med in schedule_pairs:
        local_today, _, _ = get_elder_today_window_utc(
            sched.timezone, now_utc=current_time
        )
        slot_utc = combine_local_slot_to_utc(
            local_today, sched.scheduled_time, sched.timezone
        )
        if slot_utc > current_time:
            continue

        exists = (
            db.query(MedicineLog.id)
            .filter(
                MedicineLog.schedule_id == sched.id,
                MedicineLog.scheduled_for == slot_utc,
            )
            .first()
        )
        if exists is not None:
            continue

        new_log = MedicineLog(
            elder_id=sched.elder_id,
            medicine_id=med.id,
            schedule_id=sched.id,
            status=MedicineStatus.PENDING,
            delivery_status="triggered",
            scheduled_for=slot_utc,
            triggered_at=current_time,
            responded_at=None,
            next_reminder_at=current_time
            + timedelta(seconds=active_settings.medicine_no_response_sec),
            retry_count=0,
            created_at=current_time,
        )
        db.add(new_log)
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            continue

        db.refresh(new_log)
        touched_ids.append(new_log.id)
        events.publish(
            sched.elder_id,
            "medicine_update",
            {
                "event": "prompt",
                "medicine_log_id": new_log.id,
                "medicine_id": med.id,
                "medicine_name": med.name,
                "status": MedicineStatus.PENDING.value,
                "scheduled_for": format_utc_iso(slot_utc),
            },
        )

    return touched_ids
