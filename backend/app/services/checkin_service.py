"""Daily safety check-in status, response, and reminder progression service."""

from datetime import date, datetime, timedelta
from typing import Dict, List, Optional, Set, Tuple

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
    CheckinStatus,
    DailyCheckin,
    ElderProfile,
    Schedule,
    ScheduleKind,
    User,
)
from app.schemas.checkin import CheckinRespondResponse, CheckinStatusResponse
from app.services import events
from app.services.elder_service import authorize_elder_access
from app.services.notification import DemoNotificationAdapter

UNCONFIRMED_TEXT = "Safety could not be confirmed"

CHECKIN_STATUS_LABELS: Dict[str, str] = {
    "PENDING": "Pending",
    "SAFE": "Safe",
    "UNCONFIRMED": UNCONFIRMED_TEXT,
    "NOT_SCHEDULED": "Not scheduled",
}


def get_today_checkin_status(
    elder: ElderProfile,
    db: Session,
    now_utc: Optional[datetime] = None,
) -> CheckinStatusResponse:
    """Return today's check-in state in the elder's timezone (or NOT_SCHEDULED)."""
    local_today, day_start_utc, day_end_utc = get_elder_today_window_utc(
        elder.timezone, now_utc=now_utc
    )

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
    if checkin is not None:
        status_str = checkin.status.value
        return CheckinStatusResponse(
            id=checkin.id,
            elder_id=elder.id,
            scheduled_for=checkin.scheduled_for,
            status=status_str,  # type: ignore[arg-type]
            status_label=CHECKIN_STATUS_LABELS[status_str],
            responded_at=checkin.responded_at,
            reminder_count=checkin.reminder_count,
            next_reminder_at=checkin.next_reminder_at,
        )

    schedule = (
        db.query(Schedule)
        .filter(
            Schedule.elder_id == elder.id,
            Schedule.kind == ScheduleKind.CHECKIN,
            Schedule.enabled.is_(True),
        )
        .order_by(Schedule.scheduled_time.asc(), Schedule.id.asc())
        .first()
    )
    if schedule is not None:
        slot_utc = combine_local_slot_to_utc(
            local_today, schedule.scheduled_time, schedule.timezone
        )
        return CheckinStatusResponse(
            id=None,
            elder_id=elder.id,
            scheduled_for=slot_utc,
            status="PENDING",
            status_label=CHECKIN_STATUS_LABELS["PENDING"],
        )

    return CheckinStatusResponse(
        id=None,
        elder_id=elder.id,
        scheduled_for=None,
        status="NOT_SCHEDULED",
        status_label=CHECKIN_STATUS_LABELS["NOT_SCHEDULED"],
    )


def _to_respond_schema(checkin: DailyCheckin, fallback_ts: datetime) -> CheckinRespondResponse:
    return CheckinRespondResponse(
        checkin_id=checkin.id,
        elder_id=checkin.elder_id,
        status=checkin.status,
        status_label=CHECKIN_STATUS_LABELS[checkin.status.value],
        responded_at=checkin.responded_at or fallback_ts,
    )


def _mark_checkin_safe(
    db: Session,
    checkin: DailyCheckin,
    current_time: datetime,
) -> CheckinRespondResponse:
    """Transition a PENDING check-in to SAFE idempotently or reject if closed."""
    if checkin.status == CheckinStatus.UNCONFIRMED:
        raise AppError(
            409,
            "PROMPT_CLOSED",
            "Daily check-in prompt is closed and can no longer be answered.",
        )
    if checkin.status == CheckinStatus.SAFE:
        return _to_respond_schema(checkin, current_time)

    updated = (
        db.query(DailyCheckin)
        .filter(
            DailyCheckin.id == checkin.id,
            DailyCheckin.status == CheckinStatus.PENDING,
        )
        .update(
            {
                "status": CheckinStatus.SAFE,
                "responded_at": current_time,
                "next_reminder_at": None,
            },
            synchronize_session=False,
        )
    )
    if updated == 0:
        db.rollback()
        refreshed = db.query(DailyCheckin).filter(DailyCheckin.id == checkin.id).first()
        if refreshed is not None and refreshed.status == CheckinStatus.SAFE:
            return _to_respond_schema(refreshed, current_time)
        raise AppError(
            409,
            "PROMPT_CLOSED",
            "Daily check-in prompt is closed and can no longer be answered.",
        )

    db.commit()
    db.expire(checkin)
    db.refresh(checkin)
    events.publish(
        checkin.elder_id,
        "checkin_update",
        {
            "event": "safe",
            "checkin_id": checkin.id,
            "status": CheckinStatus.SAFE.value,
            "responded_at": format_utc_iso(checkin.responded_at or current_time),
        },
    )
    return _to_respond_schema(checkin, current_time)


def respond_to_checkin(
    db: Session,
    elder: ElderProfile,
    now: Optional[datetime] = None,
) -> CheckinRespondResponse:
    """Confirm today's safety check-in as SAFE (or create today's SAFE record if answered early)."""
    current_time = ensure_utc(now) if now is not None else utcnow()
    local_today, day_start_utc, day_end_utc = get_elder_today_window_utc(
        elder.timezone, now_utc=current_time
    )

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
    if checkin is not None:
        return _mark_checkin_safe(db=db, checkin=checkin, current_time=current_time)

    schedule = (
        db.query(Schedule)
        .filter(
            Schedule.elder_id == elder.id,
            Schedule.kind == ScheduleKind.CHECKIN,
            Schedule.enabled.is_(True),
        )
        .order_by(Schedule.scheduled_time.asc(), Schedule.id.asc())
        .first()
    )
    slot_utc = (
        combine_local_slot_to_utc(local_today, schedule.scheduled_time, schedule.timezone)
        if schedule is not None
        else current_time
    )

    new_checkin = DailyCheckin(
        elder_id=elder.id,
        scheduled_for=slot_utc,
        status=CheckinStatus.SAFE,
        responded_at=current_time,
        reminder_count=0,
        next_reminder_at=None,
    )
    db.add(new_checkin)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        existing = (
            db.query(DailyCheckin)
            .filter(
                DailyCheckin.elder_id == elder.id,
                DailyCheckin.scheduled_for >= day_start_utc,
                DailyCheckin.scheduled_for < day_end_utc,
            )
            .first()
        )
        if existing is None:
            raise
        return _mark_checkin_safe(db=db, checkin=existing, current_time=current_time)

    db.refresh(new_checkin)
    events.publish(
        elder.id,
        "checkin_update",
        {
            "event": "safe",
            "checkin_id": new_checkin.id,
            "status": CheckinStatus.SAFE.value,
            "responded_at": format_utc_iso(current_time),
        },
    )
    return _to_respond_schema(new_checkin, current_time)


def respond_to_checkin_by_id(
    db: Session,
    checkin_id: int,
    user: Optional[User],
    settings: Settings,
    expected_elder_id: Optional[int] = None,
    now: Optional[datetime] = None,
    device: Optional[object] = None,
) -> CheckinRespondResponse:
    """Confirm SAFE for a specific DailyCheckin ID (used by /api/incidents/{id}/respond)."""
    checkin = db.query(DailyCheckin).filter(DailyCheckin.id == checkin_id).first()
    if checkin is None:
        raise AppError(404, "CHECKIN_NOT_FOUND", "Daily check-in not found.")

    authorize_elder_access(
        elder_id=checkin.elder_id, user=user, db=db, settings=settings, device=device
    )
    if expected_elder_id is not None and checkin.elder_id != expected_elder_id:
        raise AppError(
            422,
            "ELDER_MISMATCH",
            "Check-in does not belong to the specified elder.",
        )

    current_time = ensure_utc(now) if now is not None else utcnow()
    return _mark_checkin_safe(db=db, checkin=checkin, current_time=current_time)


def tick(
    db: Session,
    now: Optional[datetime] = None,
    settings: Optional[Settings] = None,
) -> List[int]:
    """
    Create due daily check-ins (one per elder per day) and advance overdue check-in reminders.

    After CHECKIN_MAX_REMINDERS missed reminders, marks UNCONFIRMED and sends a
    simulated family alert stating "Safety could not be confirmed".
    """
    current_time = ensure_utc(now) if now is not None else utcnow()
    active_settings = settings or get_settings()
    adapter = DemoNotificationAdapter()
    touched_ids: List[int] = []

    # 1. Process due PENDING daily check-ins
    due_checkins = (
        db.query(
            DailyCheckin.id,
            DailyCheckin.elder_id,
            DailyCheckin.reminder_count,
        )
        .filter(
            DailyCheckin.status == CheckinStatus.PENDING,
            DailyCheckin.next_reminder_at.is_not(None),
            DailyCheckin.next_reminder_at <= current_time,
        )
        .order_by(DailyCheckin.next_reminder_at.asc(), DailyCheckin.id.asc())
        .all()
    )

    for chk_id, elder_id, rem_count in due_checkins:
        if rem_count < active_settings.checkin_max_reminders:
            next_rem_count = rem_count + 1
            next_deadline = current_time + timedelta(
                seconds=active_settings.checkin_retry_sec
            )
            claimed = (
                db.query(DailyCheckin)
                .filter(
                    DailyCheckin.id == chk_id,
                    DailyCheckin.status == CheckinStatus.PENDING,
                    DailyCheckin.reminder_count == rem_count,
                    DailyCheckin.next_reminder_at.is_not(None),
                    DailyCheckin.next_reminder_at <= current_time,
                )
                .update(
                    {
                        "reminder_count": next_rem_count,
                        "next_reminder_at": next_deadline,
                    },
                    synchronize_session=False,
                )
            )
            if claimed != 1:
                db.rollback()
                continue
            db.commit()
            touched_ids.append(chk_id)
            events.publish(
                elder_id,
                "checkin_update",
                {
                    "event": "reminder",
                    "checkin_id": chk_id,
                    "status": CheckinStatus.PENDING.value,
                    "reminder_count": next_rem_count,
                },
            )
        else:
            try:
                claimed = (
                    db.query(DailyCheckin)
                    .filter(
                        DailyCheckin.id == chk_id,
                        DailyCheckin.status == CheckinStatus.PENDING,
                        DailyCheckin.reminder_count >= active_settings.checkin_max_reminders,
                        DailyCheckin.next_reminder_at.is_not(None),
                        DailyCheckin.next_reminder_at <= current_time,
                    )
                    .update(
                        {
                            "status": CheckinStatus.UNCONFIRMED,
                            "next_reminder_at": None,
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
                    event_type="checkin_update",
                    message=UNCONFIRMED_TEXT,
                    provider_reference=f"demo-checkin-unconfirmed-{chk_id}",
                    extra_payload={
                        "event": "unconfirmed",
                        "checkin_id": chk_id,
                        "status": CheckinStatus.UNCONFIRMED.value,
                    },
                    now=current_time,
                )
                db.commit()
                touched_ids.append(chk_id)
            except Exception:
                db.rollback()
                raise

    # 2. Create newly due check-ins (at most one per elder per local day)
    checkin_schedules = (
        db.query(Schedule)
        .filter(
            Schedule.kind == ScheduleKind.CHECKIN,
            Schedule.enabled.is_(True),
        )
        .order_by(Schedule.scheduled_time.asc(), Schedule.id.asc())
        .all()
    )
    seen_elder_days: Set[Tuple[int, date]] = set()
    for sched in checkin_schedules:
        local_today, day_start_utc, day_end_utc = get_elder_today_window_utc(
            sched.timezone, now_utc=current_time
        )
        if (sched.elder_id, local_today) in seen_elder_days:
            continue

        slot_utc = combine_local_slot_to_utc(
            local_today, sched.scheduled_time, sched.timezone
        )
        if slot_utc > current_time:
            continue

        existing_today = (
            db.query(DailyCheckin.id)
            .filter(
                DailyCheckin.elder_id == sched.elder_id,
                DailyCheckin.scheduled_for >= day_start_utc,
                DailyCheckin.scheduled_for < day_end_utc,
            )
            .first()
        )
        if existing_today is not None:
            seen_elder_days.add((sched.elder_id, local_today))
            continue

        new_chk = DailyCheckin(
            elder_id=sched.elder_id,
            scheduled_for=slot_utc,
            status=CheckinStatus.PENDING,
            responded_at=None,
            reminder_count=0,
            next_reminder_at=current_time
            + timedelta(seconds=active_settings.checkin_retry_sec),
        )
        db.add(new_chk)
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            seen_elder_days.add((sched.elder_id, local_today))
            continue

        seen_elder_days.add((sched.elder_id, local_today))
        db.refresh(new_chk)
        touched_ids.append(new_chk.id)
        events.publish(
            sched.elder_id,
            "checkin_update",
            {
                "event": "prompt",
                "checkin_id": new_chk.id,
                "status": CheckinStatus.PENDING.value,
                "scheduled_for": format_utc_iso(slot_utc),
            },
        )

    return touched_ids
