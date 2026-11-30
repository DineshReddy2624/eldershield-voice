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
    MedicineCreateRequest,
    MedicineListResponse,
    MedicineRespondResponse,
    MedicineResponse,
    MedicineUpdateRequest,
)
from app.services import events
from app.services.elder_service import authorize_elder_access
from app.services.notification import DemoNotificationAdapter


def create_medicine_for_elder(
    *,
    db: Session,
    elder: ElderProfile,
    payload: MedicineCreateRequest,
) -> MedicineResponse:
    """Create a medicine entry for an elder."""
    med = Medicine(
        elder_id=elder.id,
        name=payload.name,
        dosage_label=payload.dosage_label,
        instructions=payload.instructions,
        active=payload.active,
    )
    db.add(med)
    db.commit()
    db.refresh(med)
    return MedicineResponse(
        id=med.id,
        elder_id=med.elder_id,
        name=med.name,
        dosage_label=med.dosage_label,
        instructions=med.instructions,
        active=med.active,
    )


def respond_to_medicine_by_id(
    *,
    db: Session,
    medicine_id: int,
    action: str,
    user: Optional[User],
    settings: Settings,
    device: Optional[object] = None,
) -> MedicineRespondResponse:
    """Record TAKEN or LATER for a medicine, creating today's log if not yet prompted."""
    med = db.query(Medicine).filter(Medicine.id == medicine_id).first()
    if med is None:
        raise AppError(404, "MEDICINE_NOT_FOUND", "Medicine not found.")

    elder = authorize_elder_access(
        elder_id=med.elder_id, user=user, db=db, settings=settings, device=device
    )
    _, day_start_utc, day_end_utc = get_elder_today_window_utc(elder.timezone)
    log = (
        db.query(MedicineLog)
        .filter(
            MedicineLog.elder_id == elder.id,
            MedicineLog.medicine_id == med.id,
            MedicineLog.scheduled_for >= day_start_utc,
            MedicineLog.scheduled_for < day_end_utc,
        )
        .order_by(MedicineLog.scheduled_for.desc(), MedicineLog.id.desc())
        .first()
    )
    if log is None:
        sched = (
            db.query(Schedule)
            .filter(Schedule.elder_id == elder.id, Schedule.medicine_id == med.id)
            .order_by(Schedule.id.asc())
            .first()
        )
        if sched is None:
            raise AppError(404, "SCHEDULE_NOT_FOUND", "No schedule found for this medicine.")
        now_utc = utcnow()
        log = MedicineLog(
            elder_id=elder.id,
            medicine_id=med.id,
            schedule_id=sched.id,
            scheduled_for=now_utc,
            status=MedicineStatus.PENDING,
            triggered_at=now_utc,
            retry_count=0,
        )
        db.add(log)
        db.commit()
        db.refresh(log)

    return respond_to_medicine_log(
        db=db,
        log_id=log.id,
        action=action,
        user=user,
        settings=settings,
        expected_elder_id=elder.id,
        device=device,
    )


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
                    last_response_text=log.last_response_text,
                    last_response_language=log.last_response_language,
                    last_translated_response=log.last_translated_response,
                    retry_count=log.retry_count,
                    attempt_count=log.attempt_count,
                    missed_count=log.missed_count,
                    triggered_at=log.triggered_at,
                    last_attempt_at=log.last_attempt_at,
                    displayed_at=log.displayed_at,
                    acknowledged_at=log.acknowledged_at,
                    delivery_event_id=log.delivery_event_id,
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
    delivery_status_override: Optional[str] = None,
    last_response_text: Optional[str] = None,
    last_response_language: Optional[str] = None,
    last_translated_response: Optional[str] = None,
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
                    [
                        MedicineStatus.PENDING,
                        MedicineStatus.LATER,
                        MedicineStatus.DELAYED,
                    ]
                ),
            )
            .update(
                {
                    "status": MedicineStatus.TAKEN,
                    "delivery_status": delivery_status_override or "acknowledged",
                    "response_method": response_method,
                    "last_response_text": last_response_text,
                    "last_response_language": last_response_language,
                    "last_translated_response": last_translated_response,
                    "responded_at": current_time,
                    "acknowledged_at": current_time,
                    "deferred_until": None,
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

    if action in ("LATER", "NOT_TAKEN"):
        if log.status == MedicineStatus.TAKEN:
            raise AppError(
                409,
                "PROMPT_CLOSED",
                "Medicine dose has already been marked as taken.",
            )

        defer_mins = (
            defer_minutes
            if defer_minutes is not None
            else (settings.medicine_followup_min if action == "NOT_TAKEN" else settings.medicine_later_min)
        )
        defer_until = current_time + timedelta(minutes=defer_mins)
        target_status = MedicineStatus.PENDING if action == "NOT_TAKEN" else MedicineStatus.LATER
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
                    "status": target_status,
                    "delivery_status": delivery_status_override or ("not_taken" if action == "NOT_TAKEN" else "deferred"),
                    "response_method": response_method,
                    "last_response_text": last_response_text,
                    "last_response_language": last_response_language,
                    "last_translated_response": last_translated_response,
                    "responded_at": current_time,
                    "deferred_until": defer_until,
                    "next_reminder_at": defer_until,
                    "retry_count": 0,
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

    if action == "CANCEL_FOLLOWUP":
        if device is not None:
            raise AppError(403, "ADULT_ONLY", "Only an Adult caregiver can cancel medicine follow-ups.")
        if log.status == MedicineStatus.TAKEN:
            return _to_respond_schema(log)
        db.query(MedicineLog).filter(MedicineLog.id == log.id).update(
            {
                "status": MedicineStatus.MISSED_UNCONFIRMED,
                "delivery_status": "cancelled_by_adult",
                "next_reminder_at": None,
                "deferred_until": None,
                "responded_at": current_time,
            },
            synchronize_session=False,
        )
        db.commit()
        db.expire(log)
        db.refresh(log)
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
    now_utc = utcnow()
    log.delivery_status = delivery_status
    if log.triggered_at is None:
        log.triggered_at = now_utc
    if delivery_status in ("delivered_to_active_session", "displayed") and log.displayed_at is None:
        log.displayed_at = now_utc
    if delivery_status == "acknowledged" and log.acknowledged_at is None:
        log.acknowledged_at = now_utc
    db.commit()
    db.refresh(log)

    if delivery_status in ("delivery_failed", "failed"):
        try:
            from app.services import adult_notification_service

            elder_row = db.query(ElderProfile).filter(ElderProfile.id == log.elder_id).first()
            med_row = db.query(Medicine).filter(Medicine.id == log.medicine_id).first()
            if elder_row is not None:
                adult_notification_service.emit_adult_notification(
                    db=db,
                    elder=elder_row,
                    event_type="MEDICINE_DELIVERY_FAILED",
                    medicine_log_id=log.id,
                    schedule_id=log.schedule_id,
                    medicine_name=med_row.name if med_row else None,
                    medicine_status=log.status.value,
                    dedupe_key=f"med-delivery-failed-{log.id}-att-{log.attempt_count}",
                )
        except Exception:
            pass

    events.publish(
        log.elder_id,
        "medicine_update",
        {
            "event": "delivery",
            "medicine_log_id": log.id,
            "medicine_id": log.medicine_id,
            "delivery_status": delivery_status,
            "status": log.status.value,
            "attempt_count": log.attempt_count,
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

    # 1. Re-prompt due LATER, NOT_TAKEN, and MISSED_UNCONFIRMED follow-up logs
    from sqlalchemy import and_, or_

    due_followup_filter = or_(
        and_(
            MedicineLog.status.in_([MedicineStatus.LATER, MedicineStatus.MISSED_UNCONFIRMED]),
            MedicineLog.next_reminder_at.is_not(None),
            MedicineLog.next_reminder_at <= current_time,
        ),
        and_(
            MedicineLog.status == MedicineStatus.PENDING,
            MedicineLog.delivery_status == "not_taken",
            MedicineLog.deferred_until.is_not(None),
            MedicineLog.deferred_until <= current_time,
        ),
    )
    due_later = (
        db.query(
            MedicineLog.id,
            MedicineLog.elder_id,
            MedicineLog.medicine_id,
            MedicineLog.schedule_id,
            MedicineLog.attempt_count,
            MedicineLog.status,
        )
        .filter(due_followup_filter)
        .order_by(MedicineLog.next_reminder_at.asc(), MedicineLog.id.asc())
        .all()
    )
    for log_id, elder_id, medicine_id, schedule_id, cur_attempt, prev_status in due_later:
        sched_row = db.query(Schedule).filter(Schedule.id == schedule_id).first()
        med_row = db.query(Medicine).filter(Medicine.id == medicine_id).first()
        if sched_row is None or not sched_row.enabled or med_row is None or not med_row.active:
            db.query(MedicineLog).filter(MedicineLog.id == log_id).update(
                {"next_reminder_at": None, "deferred_until": None},
                synchronize_session=False,
            )
            db.commit()
            continue

        new_attempt = (cur_attempt or 1) + 1
        new_event_id = f"med-{log_id}-att-{new_attempt}"
        new_deadline = current_time + timedelta(
            seconds=active_settings.medicine_no_response_sec
        )
        claimed = (
            db.query(MedicineLog)
            .filter(
                MedicineLog.id == log_id,
                due_followup_filter,
            )
            .update(
                {
                    "status": MedicineStatus.PENDING,
                    "retry_count": 0,
                    "attempt_count": new_attempt,
                    "next_reminder_at": new_deadline,
                    "delivery_status": "dispatched",
                    "delivery_event_id": new_event_id,
                    "triggered_at": current_time,
                    "last_attempt_at": current_time,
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
        try:
            from app.services import adult_notification_service

            elder_row = db.query(ElderProfile).filter(ElderProfile.id == elder_id).first()
            if elder_row is not None:
                adult_notification_service.emit_adult_notification(
                    db=db,
                    elder=elder_row,
                    event_type="MEDICINE_FOLLOWUP_TRIGGERED",
                    medicine_log_id=log_id,
                    schedule_id=schedule_id,
                    medicine_name=med_row.name,
                    medicine_status=MedicineStatus.PENDING.value,
                    dedupe_key=f"med-followup-due-{log_id}-att-{new_attempt}",
                )
        except Exception:
            pass
        events.publish(
            elder_id,
            "medicine_update",
            {
                "event": "reminder",
                "medicine_log_id": log_id,
                "medicine_id": medicine_id,
                "schedule_id": schedule_id,
                "medicine_name": med_row.name,
                "scheduled_time": sched_row.scheduled_time,
                "attempt_count": new_attempt,
                "delivery_event_id": new_event_id,
                "is_followup": True,
                "status": MedicineStatus.PENDING.value,
                "reason": "LATER_DUE" if prev_status == MedicineStatus.LATER else "FOLLOWUP_DUE",
            },
        )

    # 2. Retry or close overdue PENDING logs
    due_pending = (
        db.query(
            MedicineLog.id,
            MedicineLog.elder_id,
            MedicineLog.medicine_id,
            MedicineLog.schedule_id,
            MedicineLog.retry_count,
            MedicineLog.attempt_count,
            MedicineLog.missed_count,
        )
        .filter(
            MedicineLog.status == MedicineStatus.PENDING,
            MedicineLog.delivery_status != "not_taken",
            MedicineLog.next_reminder_at.is_not(None),
            MedicineLog.next_reminder_at <= current_time,
        )
        .order_by(MedicineLog.next_reminder_at.asc(), MedicineLog.id.asc())
        .all()
    )
    for log_id, elder_id, medicine_id, schedule_id, retry_cnt, attempt_cnt, missed_cnt in due_pending:
        if log_id in re_prompted_ids:
            continue
        if retry_cnt < active_settings.medicine_max_retries:
            retry_deadline = current_time + timedelta(
                seconds=active_settings.medicine_no_response_sec
            )
            claimed = (
                db.query(MedicineLog)
                .filter(
                    MedicineLog.id == log_id,
                    MedicineLog.status == MedicineStatus.PENDING,
                    MedicineLog.retry_count == retry_cnt,
                    MedicineLog.next_reminder_at.is_not(None),
                    MedicineLog.next_reminder_at <= current_time,
                )
                .update(
                    {
                        "retry_count": retry_cnt + 1,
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
                sched_row = db.query(Schedule).filter(Schedule.id == schedule_id).first()
                sched_active = bool(sched_row is not None and sched_row.enabled)
                next_followup_at = (
                    current_time + timedelta(minutes=active_settings.medicine_followup_min)
                    if sched_active
                    else None
                )
                new_missed = (missed_cnt or 0) + 1
                claimed = (
                    db.query(MedicineLog)
                    .filter(
                        MedicineLog.id == log_id,
                        MedicineLog.status == MedicineStatus.PENDING,
                        MedicineLog.retry_count >= active_settings.medicine_max_retries,
                        MedicineLog.next_reminder_at.is_not(None),
                        MedicineLog.next_reminder_at <= current_time,
                    )
                    .update(
                        {
                            "status": MedicineStatus.MISSED_UNCONFIRMED,
                            "missed_count": new_missed,
                            "next_reminder_at": next_followup_at,
                            "deferred_until": next_followup_at,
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
                    message="Medicine reminder missed or unconfirmed",
                    provider_reference=f"demo-med-missed-{log_id}-att-{attempt_cnt or 1}",
                    extra_payload={
                        "event": "missed",
                        "medicine_log_id": log_id,
                        "medicine_id": medicine_id,
                        "status": MedicineStatus.MISSED_UNCONFIRMED.value,
                        "attempt_count": attempt_cnt or 1,
                        "missed_count": new_missed,
                        "next_reminder_at": format_utc_iso(next_followup_at) if next_followup_at else None,
                    },
                    now=current_time,
                )
                db.commit()
                try:
                    from app.services import adult_notification_service

                    elder_row = db.query(ElderProfile).filter(ElderProfile.id == elder_id).first()
                    med_row = db.query(Medicine).filter(Medicine.id == medicine_id).first()
                    if elder_row is not None:
                        adult_notification_service.emit_adult_notification(
                            db=db,
                            elder=elder_row,
                            event_type="MEDICINE_REMINDER_MISSED",
                            medicine_log_id=log_id,
                            schedule_id=schedule_id,
                            medicine_name=med_row.name if med_row else None,
                            medicine_status=MedicineStatus.MISSED_UNCONFIRMED.value,
                            next_reminder_at=next_followup_at,
                            next_reminder_minutes=active_settings.medicine_followup_min,
                            dedupe_key=f"med-missed-{log_id}-att-{attempt_cnt or 1}",
                        )
                except Exception:
                    pass
                events.publish(
                    elder_id,
                    "medicine_update",
                    {
                        "event": "missed",
                        "medicine_log_id": log_id,
                        "medicine_id": medicine_id,
                        "schedule_id": schedule_id,
                        "status": MedicineStatus.MISSED_UNCONFIRMED.value,
                        "attempt_count": attempt_cnt or 1,
                        "missed_count": new_missed,
                        "next_reminder_at": format_utc_iso(next_followup_at) if next_followup_at else None,
                    },
                )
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
        if getattr(sched, "recurrence_type", "DAILY") == "DATE_RANGE":
            if sched.start_date is not None and local_today < sched.start_date:
                continue
            if sched.end_date is not None and local_today > sched.end_date:
                sched.enabled = False
                if sched.completed_at is None:
                    sched.completed_at = current_time
                db.commit()
                events.publish(
                    sched.elder_id,
                    "schedule_update",
                    {"event": "completed", "schedule_id": sched.id},
                )
                continue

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

        new_event_id = f"med-due-{sched.id}-{int(slot_utc.timestamp())}"
        new_log = MedicineLog(
            elder_id=sched.elder_id,
            medicine_id=med.id,
            schedule_id=sched.id,
            status=MedicineStatus.PENDING,
            delivery_status="dispatched",
            delivery_event_id=new_event_id,
            scheduled_for=slot_utc,
            triggered_at=current_time,
            last_attempt_at=current_time,
            responded_at=None,
            next_reminder_at=current_time
            + timedelta(seconds=active_settings.medicine_no_response_sec),
            retry_count=0,
            attempt_count=1,
            missed_count=0,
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
        try:
            from app.services import adult_notification_service

            elder_row = db.query(ElderProfile).filter(ElderProfile.id == sched.elder_id).first()
            if elder_row is not None:
                adult_notification_service.emit_adult_notification(
                    db=db,
                    elder=elder_row,
                    event_type="MEDICINE_REMINDER_TRIGGERED",
                    medicine_log_id=new_log.id,
                    schedule_id=sched.id,
                    medicine_name=med.name,
                    medicine_status=MedicineStatus.PENDING.value,
                    dedupe_key=f"med-triggered-{new_log.id}-att-1",
                )
        except Exception:
            pass
        events.publish(
            sched.elder_id,
            "medicine_update",
            {
                "event": "prompt",
                "medicine_log_id": new_log.id,
                "medicine_id": med.id,
                "schedule_id": sched.id,
                "medicine_name": med.name,
                "scheduled_time": sched.scheduled_time,
                "attempt_count": 1,
                "delivery_event_id": new_event_id,
                "is_followup": False,
                "status": MedicineStatus.PENDING.value,
                "scheduled_for": format_utc_iso(slot_utc),
                "reason": "SCHEDULED_DUE",
            },
        )

    return touched_ids


def update_medicine_for_elder(
    *,
    db: Session,
    medicine_id: int,
    payload: MedicineUpdateRequest,
    adult: User,
    settings: Settings,
) -> MedicineResponse:
    """Update an existing medicine's name, dosage, instructions, or active flag (Adult only)."""
    med = db.query(Medicine).filter(Medicine.id == medicine_id).first()
    if med is None:
        raise AppError(404, "MEDICINE_NOT_FOUND", "Medicine not found.")
    authorize_elder_access(elder_id=med.elder_id, user=adult, db=db, settings=settings)

    if payload.name is not None:
        med.name = payload.name
    if payload.dosage_label is not None:
        med.dosage_label = payload.dosage_label
    if payload.instructions is not None:
        med.instructions = payload.instructions
    if payload.active is not None:
        med.active = payload.active

    db.commit()
    db.refresh(med)
    return MedicineResponse(
        id=med.id,
        elder_id=med.elder_id,
        name=med.name,
        dosage_label=med.dosage_label,
        instructions=med.instructions,
        active=med.active,
    )


def delete_medicine_for_elder(
    *,
    db: Session,
    medicine_id: int,
    adult: User,
    settings: Settings,
) -> None:
    """Delete a medicine and its linked schedules and logs (Adult only)."""
    med = db.query(Medicine).filter(Medicine.id == medicine_id).first()
    if med is None:
        raise AppError(404, "MEDICINE_NOT_FOUND", "Medicine not found.")
    authorize_elder_access(elder_id=med.elder_id, user=adult, db=db, settings=settings)

    db.query(MedicineLog).filter(MedicineLog.medicine_id == med.id).delete(synchronize_session=False)
    db.query(Schedule).filter(Schedule.medicine_id == med.id).delete(synchronize_session=False)
    db.delete(med)
    db.commit()
