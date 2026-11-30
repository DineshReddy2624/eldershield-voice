"""Validates voice intents, manages confirmation/disambiguation, and dispatches to backend services."""

from typing import Any, Dict, Optional
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from app.config import Settings
from app.core.time import utcnow
from app.models import ElderDevice, ElderProfile, MedicineStatus, User
from app.schemas.voice import VoiceCommandRequest, VoiceCommandResponse
from app.services import checkin_service, elder_service, escalation, medicine_service
from app.services.audit_service import record_audit_log
from app.services.voice.conversation_manager import (
    VoiceSessionState,
    get_voice_session,
    reset_voice_session,
)
from app.services.voice.intent_engine import match_intent
from app.services.voice.intelligence import propose_intent_with_local_llm
from app.services.voice.language_processor import (
    SUPPORTED_LANGUAGES,
    normalize_transcript,
    resolve_language_code,
)
from app.services.voice.response_generator import render_reply

_LANG_DISPLAY = {item["code"]: item["name"] for item in SUPPORTED_LANGUAGES}


def _actor_scope(user: Optional[User], device: Optional[ElderDevice]) -> str:
    if device is not None:
        return f"device:{device.id}"
    if user is not None:
        return f"user:{user.id}"
    return "demo"


def _pending_medicines(elder: ElderProfile, db: Session) -> list:
    med_list = medicine_service.list_medicines_with_today_status(elder=elder, db=db)
    return [
        item
        for item in med_list.items
        if item.active_log_id is not None
        and item.today_status in (MedicineStatus.PENDING, MedicineStatus.LATER, MedicineStatus.DELAYED)
    ]


def _match_medicine_in_transcript(normalized: str, pending: list) -> Optional[Any]:
    for item in pending:
        clean_name = item.name.lower().replace("(demo)", "").strip()
        if clean_name and clean_name in normalized:
            return item
        words = [w for w in clean_name.split() if len(w) > 2]
        if any(w in normalized for w in words):
            return item
    return None


def _finish(
    session: VoiceSessionState,
    *,
    intent: str,
    confidence: float,
    lang: str,
    reply_text: str,
    navigation_target: Optional[str] = None,
    action_result: Optional[Dict[str, Any]] = None,
) -> VoiceCommandResponse:
    session.last_intent = intent
    session.last_reply_text = reply_text
    session.updated_at = utcnow()
    return VoiceCommandResponse(
        intent=intent,
        confidence=confidence,
        state=session.state,
        reply_text=reply_text,
        speech_rate=session.speech_rate,
        language=lang,
        requires_confirmation=session.state == "AWAITING_CONFIRMATION",
        pending_action=session.pending_action,
        navigation_target=navigation_target,
        action_result=action_result,
    )


def _execute_confirmed_action(
    *,
    session: VoiceSessionState,
    elder: ElderProfile,
    user: Optional[User],
    device: Optional[ElderDevice],
    db: Session,
    settings: Settings,
    lang: str,
    confidence: float,
) -> VoiceCommandResponse:
    pending = session.pending_action
    log_id = session.pending_medicine_log_id
    med_name = session.pending_medicine_name or "medicine"

    session.pending_action = None
    session.state = "IDLE"

    if pending == "SOS":
        inc = escalation.trigger_sos(db=db, elder=elder, source="voice", settings=settings)
        session.state = "SOS_ACTIVE"
        session.active_incident_id = inc.id
        record_audit_log(
            db,
            actor_type="elder_device" if device else ("family" if user else "system"),
            actor_id=str(device.id if device else (user.id if user else "demo")),
            action="VOICE_SOS_TRIGGERED",
            target_type="sos_incident",
            target_id=str(inc.id),
        )
        db.commit()
        reply = render_reply(lang, "sos_started", seconds=settings.sos_cancel_window_sec)
        return _finish(
            session,
            intent="SOS",
            confidence=confidence,
            lang=lang,
            reply_text=reply,
            action_result={"incident_id": inc.id, "status": inc.status.value},
        )

    if pending == "TAKEN" and log_id is not None:
        res = medicine_service.respond_to_medicine_log(
            db=db,
            log_id=log_id,
            action="TAKEN",
            user=user,
            settings=settings,
            device=device,
            response_method="voice",
        )
        session.pending_medicine_log_id = None
        session.pending_medicine_name = None
        record_audit_log(
            db,
            actor_type="elder_device" if device else ("family" if user else "system"),
            actor_id=str(device.id if device else (user.id if user else "demo")),
            action="VOICE_MEDICINE_TAKEN",
            target_type="medicine_log",
            target_id=str(res.medicine_log_id),
        )
        db.commit()
        reply = render_reply(lang, "medicine_taken_done", name=med_name)
        return _finish(
            session,
            intent="TAKEN",
            confidence=confidence,
            lang=lang,
            reply_text=reply,
            action_result={"medicine_log_id": res.medicine_log_id, "status": res.status.value},
        )

    return _finish(session, intent="UNKNOWN", confidence=confidence, lang=lang, reply_text=render_reply(lang, "unknown"))


def process_voice_command(
    *,
    payload: VoiceCommandRequest,
    elder: ElderProfile,
    user: Optional[User],
    device: Optional[ElderDevice],
    db: Session,
    settings: Settings,
) -> VoiceCommandResponse:
    """Process a spoken transcript through intent matching, conversation state, and real backend actions."""
    scope = _actor_scope(user, device)
    session = get_voice_session(scope, elder.id)
    lang = resolve_language_code(payload.locale or elder.language)
    normalized = normalize_transcript(payload.transcript)

    matched = match_intent(payload.transcript, payload.locale, payload.confidence)
    effective_conf = min(payload.confidence, matched.confidence)
    intent = matched.intent

    if effective_conf < settings.voice_confidence_threshold and intent != "AMBIGUOUS":
        intent = "UNKNOWN"

    # If deterministic rules returned UNKNOWN, consult local Ollama Intelligence Engine
    # (strictly bounded timeout, never executes arbitrary code, falls back safely to UNKNOWN)
    if intent == "UNKNOWN" and len(normalized) >= 3:
        proposal = propose_intent_with_local_llm(
            transcript=payload.transcript,
            language=lang,
            conversation_state=session.state,
            pending_medicine_name=session.pending_medicine_name,
        )
        if (
            proposal is not None
            and proposal["intent"] != "UNKNOWN"
            and proposal["confidence"] >= settings.voice_confidence_threshold
        ):
            # Never allow low-confidence LLM proposal to trigger TAKEN/CONFIRM_YES
            if proposal["intent"] in ("TAKEN", "CONFIRM_YES") and proposal["confidence"] < 0.85:
                intent = "AMBIGUOUS"
            else:
                intent = proposal["intent"]
                effective_conf = min(payload.confidence, proposal["confidence"])

    if intent == "AMBIGUOUS":
        return _finish(
            session,
            intent="AMBIGUOUS",
            confidence=effective_conf,
            lang=lang,
            reply_text=render_reply(lang, "ambiguous_clarify"),
        )

    # Handle disambiguation follow-up if user names a medicine
    if session.state == "DISAMBIGUATE_MEDICINE":
        pending = _pending_medicines(elder, db)
        chosen = _match_medicine_in_transcript(normalized, pending)
        if chosen is not None and chosen.active_log_id is not None:
            session.state = "AWAITING_CONFIRMATION"
            session.pending_action = "TAKEN"
            session.pending_medicine_log_id = chosen.active_log_id
            session.pending_medicine_name = chosen.name
            session.candidate_medicines = []
            reply = render_reply(lang, "medicine_taken_confirm", name=chosen.name)
            return _finish(session, intent="TAKEN", confidence=effective_conf, lang=lang, reply_text=reply)

    # Handle yes/no confirmation or follow-up question when awaiting confirmation
    if session.state == "AWAITING_CONFIRMATION":
        if intent == "MEDICINE_STATUS" and session.pending_medicine_name:
            reply = render_reply(
                lang,
                "medicine_single",
                name=session.pending_medicine_name,
                dosage="",
            )
            return _finish(
                session,
                intent="MEDICINE_STATUS",
                confidence=effective_conf,
                lang=lang,
                reply_text=reply,
            )
        if intent == "CONFIRM_YES":
            return _execute_confirmed_action(
                session=session,
                elder=elder,
                user=user,
                device=device,
                db=db,
                settings=settings,
                lang=lang,
                confidence=effective_conf,
            )
        if intent in ("CONFIRM_NO", "CANCEL"):
            was_taken_confirm = session.pending_action == "TAKEN"
            med_log_id = session.pending_medicine_log_id
            session.state = "IDLE"
            session.pending_action = None
            if was_taken_confirm and med_log_id is not None:
                res = medicine_service.respond_to_medicine_log(
                    db=db,
                    log_id=med_log_id,
                    action="LATER",
                    user=user,
                    settings=settings,
                    device=device,
                    defer_minutes=10,
                    response_method="voice",
                )
                return _finish(
                    session,
                    intent="LATER",
                    confidence=effective_conf,
                    lang=lang,
                    reply_text=render_reply(lang, "medicine_later_done", minutes=10),
                    action_result={"medicine_log_id": res.medicine_log_id, "status": res.status.value},
                )
            return _finish(
                session,
                intent="CANCEL",
                confidence=effective_conf,
                lang=lang,
                reply_text=render_reply(lang, "cancelled"),
            )

    # Immediate SOS execution (never delayed)
    if intent == "SOS":
        session.pending_action = "SOS"
        return _execute_confirmed_action(
            session=session,
            elder=elder,
            user=user,
            device=device,
            db=db,
            settings=settings,
            lang=lang,
            confidence=effective_conf,
        )

    if intent == "HELP":
        session.state = "AWAITING_CONFIRMATION"
        session.pending_action = "SOS"
        return _finish(
            session,
            intent="HELP",
            confidence=effective_conf,
            lang=lang,
            reply_text=render_reply(lang, "help_confirm"),
        )

    if intent == "CANCEL":
        if session.active_incident_id is not None:
            try:
                inc = escalation.cancel_sos(
                    db=db,
                    incident_id=session.active_incident_id,
                    user=user,
                    settings=settings,
                    device=device,
                )
                session.state = "IDLE"
                session.active_incident_id = None
                return _finish(
                    session,
                    intent="CANCEL",
                    confidence=effective_conf,
                    lang=lang,
                    reply_text=render_reply(lang, "sos_cancelled"),
                    action_result={"incident_id": inc.id, "status": inc.status.value},
                )
            except Exception:
                pass
        session.state = "IDLE"
        session.pending_action = None
        return _finish(session, intent="CANCEL", confidence=effective_conf, lang=lang, reply_text=render_reply(lang, "cancelled"))

    if intent == "MEDICINE_STATUS":
        pending = _pending_medicines(elder, db)
        if not pending:
            return _finish(session, intent="MEDICINE_STATUS", confidence=effective_conf, lang=lang, reply_text=render_reply(lang, "medicine_none"))
        if len(pending) == 1:
            med = pending[0]
            session.state = "AWAITING_CONFIRMATION"
            session.pending_action = "TAKEN"
            session.pending_medicine_log_id = med.active_log_id
            session.pending_medicine_name = med.name
            reply = render_reply(lang, "medicine_single", name=med.name, dosage=med.dosage_label)
            return _finish(
                session,
                intent="MEDICINE_STATUS",
                confidence=effective_conf,
                lang=lang,
                reply_text=reply,
                action_result={"medicines": [{"name": med.name, "dosage": med.dosage_label, "status": med.today_status.value if med.today_status else "PENDING"}]},
            )
        session.state = "DISAMBIGUATE_MEDICINE"
        session.candidate_medicines = [{"log_id": m.active_log_id, "name": m.name} for m in pending]
        names = ", ".join(m.name for m in pending)
        reply = render_reply(lang, "medicine_multiple", count=len(pending), names=names)
        return _finish(
            session,
            intent="MEDICINE_STATUS",
            confidence=effective_conf,
            lang=lang,
            reply_text=reply,
            action_result={"medicines": [{"name": m.name, "dosage": m.dosage_label, "status": m.today_status.value if m.today_status else "PENDING"} for m in pending]},
        )

    if intent == "TAKEN":
        pending = _pending_medicines(elder, db)
        if not pending:
            return _finish(session, intent="TAKEN", confidence=effective_conf, lang=lang, reply_text=render_reply(lang, "medicine_none"))
        chosen = _match_medicine_in_transcript(normalized, pending)
        if chosen is None and session.pending_medicine_log_id is not None:
            chosen = next((m for m in pending if m.active_log_id == session.pending_medicine_log_id), None)
        if chosen is None and len(pending) == 1:
            chosen = pending[0]
        if chosen is None:
            session.state = "DISAMBIGUATE_MEDICINE"
            names = ", ".join(m.name for m in pending)
            return _finish(
                session,
                intent="TAKEN",
                confidence=effective_conf,
                lang=lang,
                reply_text=render_reply(lang, "medicine_multiple", count=len(pending), names=names),
            )
        session.state = "AWAITING_CONFIRMATION"
        session.pending_action = "TAKEN"
        session.pending_medicine_log_id = chosen.active_log_id
        session.pending_medicine_name = chosen.name
        return _finish(
            session,
            intent="TAKEN",
            confidence=effective_conf,
            lang=lang,
            reply_text=render_reply(lang, "medicine_taken_confirm", name=chosen.name),
        )

    if intent == "NOT_TAKEN":
        pending = _pending_medicines(elder, db)
        target = next(
            (m for m in pending if m.active_log_id == session.pending_medicine_log_id),
            pending[0] if pending else None,
        )
        if target is None or target.active_log_id is None:
            return _finish(
                session,
                intent="NOT_TAKEN",
                confidence=effective_conf,
                lang=lang,
                reply_text=render_reply(lang, "medicine_none"),
            )
        session.state = "IDLE"
        session.pending_action = None
        session.pending_medicine_log_id = target.active_log_id
        session.pending_medicine_name = target.name
        return _finish(
            session,
            intent="NOT_TAKEN",
            confidence=effective_conf,
            lang=lang,
            reply_text=render_reply(lang, "not_taken_prompt", name=target.name),
        )

    if intent in ("LATER", "CONFIRM_NO"):
        pending = _pending_medicines(elder, db)
        target = next(
            (m for m in pending if m.active_log_id == session.pending_medicine_log_id),
            pending[0] if pending else None,
        )
        if target is None or target.active_log_id is None:
            return _finish(session, intent="LATER", confidence=effective_conf, lang=lang, reply_text=render_reply(lang, "medicine_none"))
        defer_mins = 10 if intent == "CONFIRM_NO" else settings.medicine_later_min
        res = medicine_service.respond_to_medicine_log(
            db=db,
            log_id=target.active_log_id,
            action="LATER",
            user=user,
            settings=settings,
            device=device,
            defer_minutes=defer_mins,
            response_method="voice",
        )
        return _finish(
            session,
            intent="LATER",
            confidence=effective_conf,
            lang=lang,
            reply_text=render_reply(lang, "medicine_later_done", minutes=defer_mins),
            action_result={"medicine_log_id": res.medicine_log_id, "status": res.status.value},
        )

    if intent == "SAFE":
        chk = checkin_service.respond_to_checkin(db=db, elder=elder)
        return _finish(
            session,
            intent="SAFE",
            confidence=effective_conf,
            lang=lang,
            reply_text=render_reply(lang, "checkin_safe_done"),
            action_result={"checkin_id": chk.checkin_id, "status": chk.status.value},
        )

    if intent == "CONTACT_INFO":
        contacts = elder_service.list_elder_contacts(elder=elder, db=db)
        enabled = [c for c in contacts if c.enabled]
        if not enabled:
            return _finish(session, intent="CONTACT_INFO", confidence=effective_conf, lang=lang, reply_text=render_reply(lang, "contact_none"))
        primary = enabled[0]
        return _finish(
            session,
            intent="CONTACT_INFO",
            confidence=effective_conf,
            lang=lang,
            reply_text=render_reply(lang, "contact_info", name=primary.name),
            action_result={"contact_name": primary.name, "priority": primary.priority},
        )

    if intent == "SCHEDULE_STATUS":
        pending = _pending_medicines(elder, db)
        chk = checkin_service.get_today_checkin_status(elder=elder, db=db)
        return _finish(
            session,
            intent="SCHEDULE_STATUS",
            confidence=effective_conf,
            lang=lang,
            reply_text=render_reply(
                lang,
                "schedule_summary",
                med_count=len(pending),
                checkin_status=chk.status.value,
            ),
            action_result={"pending_medicines": len(pending), "checkin_status": chk.status.value},
        )

    if intent == "CHANGE_LANGUAGE":
        target_lang = matched.entities.get("target_language")
        if not target_lang:
            return _finish(session, intent="CHANGE_LANGUAGE", confidence=effective_conf, lang=lang, reply_text=render_reply(lang, "language_prompt"))
        elder.language = target_lang
        db.commit()
        return _finish(
            session,
            intent="CHANGE_LANGUAGE",
            confidence=effective_conf,
            lang=target_lang,
            reply_text=render_reply(target_lang, "language_changed", language_name=_LANG_DISPLAY.get(target_lang, target_lang)),
            action_result={"language": target_lang},
        )

    if intent == "REPEAT":
        reply = session.last_reply_text or render_reply(lang, "greeting", elder_name=elder.display_name)
        return _finish(session, intent="REPEAT", confidence=effective_conf, lang=lang, reply_text=reply)

    if intent == "SPEAK_SLOWER":
        session.speech_rate = "slow"
        return _finish(session, intent="SPEAK_SLOWER", confidence=effective_conf, lang=lang, reply_text=render_reply(lang, "slower_enabled"))

    if intent == "TIME_DATE":
        now_local = utcnow().astimezone(ZoneInfo(elder.timezone))
        return _finish(
            session,
            intent="TIME_DATE",
            confidence=effective_conf,
            lang=lang,
            reply_text=render_reply(
                lang,
                "time_date",
                date_str=now_local.strftime("%A, %B %d"),
                time_str=now_local.strftime("%I:%M %p"),
            ),
        )

    if intent == "NAVIGATE":
        route = matched.entities.get("route", "/elder")
        return _finish(
            session,
            intent="NAVIGATE",
            confidence=effective_conf,
            lang=lang,
            reply_text=render_reply(lang, "navigate", destination=route),
            navigation_target=route,
        )

    if intent == "GREETING":
        return _finish(
            session,
            intent="GREETING",
            confidence=effective_conf,
            lang=lang,
            reply_text=render_reply(lang, "greeting", elder_name=elder.display_name),
        )

    return _finish(session, intent="UNKNOWN", confidence=effective_conf, lang=lang, reply_text=render_reply(lang, "unknown"))


def confirm_pending_voice_action(
    *,
    elder: ElderProfile,
    user: Optional[User],
    device: Optional[ElderDevice],
    db: Session,
    settings: Settings,
) -> VoiceCommandResponse:
    """Confirm the current pending voice action via touch or explicit confirm endpoint."""
    session = get_voice_session(_actor_scope(user, device), elder.id)
    lang = resolve_language_code(elder.language)
    return _execute_confirmed_action(
        session=session,
        elder=elder,
        user=user,
        device=device,
        db=db,
        settings=settings,
        lang=lang,
        confidence=1.0,
    )


def cancel_pending_voice_action(
    *,
    elder: ElderProfile,
    user: Optional[User],
    device: Optional[ElderDevice],
    db: Session,
    settings: Settings,
) -> VoiceCommandResponse:
    """Cancel any pending confirmation or active SOS in cancel window."""
    session = get_voice_session(_actor_scope(user, device), elder.id)
    lang = resolve_language_code(elder.language)
    if session.active_incident_id is not None:
        try:
            inc = escalation.cancel_sos(
                db=db,
                incident_id=session.active_incident_id,
                user=user,
                settings=settings,
                device=device,
            )
            session.state = "IDLE"
            session.active_incident_id = None
            return _finish(
                session,
                intent="CANCEL",
                confidence=1.0,
                lang=lang,
                reply_text=render_reply(lang, "sos_cancelled"),
                action_result={"incident_id": inc.id, "status": inc.status.value},
            )
        except Exception:
            pass
    reset_voice_session(_actor_scope(user, device), elder.id)
    return _finish(session, intent="CANCEL", confidence=1.0, lang=lang, reply_text=render_reply(lang, "cancelled"))
