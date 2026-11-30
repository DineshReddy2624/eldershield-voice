"""Unified Adult notification service with Adult-language translation and SSE push."""

from datetime import datetime
from typing import List, Optional

from sqlalchemy.orm import Session

from app.core.time import format_utc_iso, utcnow
from app.models import AdultNotification, ElderFamilyLink, ElderProfile, User
from app.services import events
from app.services.voice.language_processor import resolve_language_code
from app.services.voice.translator import translate_elder_response


def get_adult_preferred_language(db: Session, elder_id: int) -> str:
    """Resolve the linked primary Adult caregiver's preferred_language (defaults to 'en')."""
    link = (
        db.query(ElderFamilyLink)
        .filter(ElderFamilyLink.elder_id == elder_id)
        .order_by(ElderFamilyLink.id.asc())
        .first()
    )
    if link is not None:
        user = db.query(User).filter(User.id == link.user_id).first()
        if user is not None and user.preferred_language:
            return resolve_language_code(user.preferred_language)
    return "en"


def emit_adult_notification(
    *,
    db: Session,
    elder: ElderProfile,
    event_type: str,
    medicine_log_id: Optional[int] = None,
    schedule_id: Optional[int] = None,
    medicine_name: Optional[str] = None,
    original_transcript: Optional[str] = None,
    detected_intent: Optional[str] = None,
    medicine_status: Optional[str] = None,
    next_reminder_at: Optional[datetime] = None,
    next_reminder_minutes: int = 10,
    dedupe_key: Optional[str] = None,
    use_llm_for_freeform: bool = True,
) -> AdultNotification:
    """Create a translated AdultNotification (idempotent by dedupe_key) and publish via SSE."""
    if dedupe_key:
        existing = (
            db.query(AdultNotification)
            .filter(AdultNotification.dedupe_key == dedupe_key)
            .first()
        )
        if existing is not None:
            return existing

    adult_lang = get_adult_preferred_language(db, elder.id)
    elder_lang = resolve_language_code(elder.language)
    tr = translate_elder_response(
        event_type=event_type,
        elder_language=elder_lang,
        adult_language=adult_lang,
        original_transcript=original_transcript,
        medicine_name=medicine_name,
        next_reminder_minutes=next_reminder_minutes,
        use_llm_for_freeform=use_llm_for_freeform,
    )

    notif = AdultNotification(
        elder_id=elder.id,
        medicine_log_id=medicine_log_id,
        schedule_id=schedule_id,
        event_type=event_type,
        elder_name=elder.display_name,
        medicine_name=medicine_name,
        original_transcript=original_transcript,
        elder_language=elder_lang,
        translated_message=tr.translated_text,
        adult_language=adult_lang,
        translation_available=tr.translation_available,
        detected_intent=detected_intent,
        medicine_status=medicine_status,
        next_reminder_at=next_reminder_at,
        is_read=False,
        dedupe_key=dedupe_key,
        created_at=utcnow(),
    )
    db.add(notif)
    db.commit()
    db.refresh(notif)

    events.publish(
        elder.id,
        "adult_notification",
        {
            "id": notif.id,
            "event_type": notif.event_type,
            "elder_name": notif.elder_name,
            "medicine_name": notif.medicine_name,
            "original_transcript": notif.original_transcript,
            "translated_message": notif.translated_message,
            "adult_language": notif.adult_language,
            "translation_available": notif.translation_available,
            "detected_intent": notif.detected_intent,
            "medicine_status": notif.medicine_status,
            "next_reminder_at": format_utc_iso(notif.next_reminder_at) if notif.next_reminder_at else None,
            "created_at": format_utc_iso(notif.created_at),
        },
    )
    return notif


def list_adult_notifications(db: Session, elder_id: int, limit: int = 50) -> List[AdultNotification]:
    """Return newest notifications for the authorized elder."""
    return (
        db.query(AdultNotification)
        .filter(AdultNotification.elder_id == elder_id)
        .order_by(AdultNotification.created_at.desc(), AdultNotification.id.desc())
        .limit(max(1, min(limit, 100)))
        .all()
    )


def mark_notification_read(db: Session, elder_id: int, notification_id: int) -> Optional[AdultNotification]:
    notif = (
        db.query(AdultNotification)
        .filter(AdultNotification.id == notification_id, AdultNotification.elder_id == elder_id)
        .first()
    )
    if notif is None:
        return None
    notif.is_read = True
    db.commit()
    db.refresh(notif)
    return notif


def mark_all_notifications_read(db: Session, elder_id: int) -> int:
    count = (
        db.query(AdultNotification)
        .filter(AdultNotification.elder_id == elder_id, AdultNotification.is_read == False)  # noqa: E712
        .update({"is_read": True}, synchronize_session=False)
    )
    db.commit()
    return int(count)
