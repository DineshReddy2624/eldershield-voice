"""Validates voice intents, manages confirmation/disambiguation, and dispatches to backend services."""

from typing import Any, Dict, Optional
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from app.config import Settings
from app.core.exceptions import AppError
from app.core.time import utcnow
from app.models import ElderDevice, ElderProfile, FamilyContact, Medicine, MedicineLog, MedicineStatus, Schedule, User
from app.schemas.voice import VoiceCommandRequest, VoiceCommandResponse
from app.services import adult_notification_service, checkin_service, elder_service, escalation, medicine_service
from app.services.audit_service import record_audit_log
from app.services.voice.checkin_classifier import classify_checkin_response
from app.services.voice.conversation_manager import (
    VoiceSessionState,
    append_conversation_turn,
    clear_expired_or_completed_medicine_context,
    get_recent_turns_for_prompt,
    get_replayed_response,
    get_voice_session,
    reset_voice_session,
    resolve_followup_reference,
    set_active_medicine_context,
    store_replayed_response,
)
from app.services.voice.intent_engine import (
    classify_conversation_category,
    detect_conversational_subintent,
    extract_delay_minutes,
    match_intent,
)
from app.services.voice.intelligence import propose_intent_with_local_llm
from app.services.voice.language_processor import (
    SUPPORTED_LANGUAGES,
    normalize_transcript,
    resolve_language_code,
)
from app.services.voice.response_generator import format_localized_clock_time, render_reply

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


def _build_grounding_summary(elder: ElderProfile, db: Session) -> str:
    """Build a compact verified DB summary so the local LLM never invents facts."""
    meds = medicine_service.list_medicines_with_today_status(elder=elder, db=db).items
    med_names = [m.name for m in meds[:4]]
    chk = checkin_service.get_today_checkin_status(elder=elder, db=db)
    contacts = (
        db.query(FamilyContact)
        .filter(FamilyContact.elder_id == elder.id)
        .order_by(FamilyContact.priority.asc())
        .limit(2)
        .all()
    )
    contact_names = [c.name for c in contacts]
    return (
        f"elder={elder.display_name}, lang={elder.language}, "
        f"medicines={med_names or 'none'}, checkin={chk.status}, "
        f"contacts={contact_names or 'none'}"
    )


_PROPOSED_ACTION_TO_INTENT: Dict[str, str] = {
    "GET_TODAY_MEDICINES": "TODAY_MEDICINES",
    "GET_NEXT_MEDICINE": "NEXT_MEDICINE",
    "GET_MEDICINE_STATUS": "MEDICINE_STATUS",
    "GET_ELDER_PROFILE": "ELDER_PROFILE_INFO",
    "GET_FAMILY_CONTACTS": "CONTACT_INFO",
    "GET_CHECKIN_STATUS": "CHECKIN_STATUS",
    "REQUEST_FAMILY_HELP": "HELP",
    "MARK_CHECKIN_SAFE": "SAFE",
    "REPEAT_LAST_RESPONSE": "REPEAT",
    "CHANGE_LANGUAGE": "CHANGE_LANGUAGE",
}


def _finish(
    session: VoiceSessionState,
    *,
    intent: str,
    confidence: float,
    lang: str,
    reply_text: str,
    category: Optional[str] = None,
    needs_clarification: Optional[bool] = None,
    navigation_target: Optional[str] = None,
    action_result: Optional[Dict[str, Any]] = None,
) -> VoiceCommandResponse:
    resolved_category = category or classify_conversation_category(
        intent,
        needs_clarification=bool(needs_clarification),
    )
    clarify_flag = (
        needs_clarification
        if needs_clarification is not None
        else (intent in ("AMBIGUOUS", "UNKNOWN", "CLARIFICATION_REQUIRED") or resolved_category == "CLARIFICATION_REQUIRED")
    )
    session.last_intent = intent
    session.last_reply_text = reply_text
    session.updated_at = utcnow()
    append_conversation_turn(
        session,
        role="assistant",
        text=reply_text,
        language=lang,
        category=resolved_category,
        intent=intent,
    )
    return VoiceCommandResponse(
        intent=intent,
        category=resolved_category,
        confidence=confidence,
        state=session.state,
        reply_text=reply_text,
        speech_rate=session.speech_rate,
        language=lang,
        requires_confirmation=session.state == "AWAITING_CONFIRMATION",
        needs_clarification=clarify_flag,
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
    transcript: Optional[str] = None,
) -> VoiceCommandResponse:
    pending = session.pending_action
    log_id = session.pending_medicine_log_id
    med_name = session.pending_medicine_name or "medicine"

    session.pending_action = None
    session.active_question = None
    session.state = "IDLE"

    if pending == "CHECKIN_HELP":
        chk = checkin_service.respond_to_checkin(
            db=db,
            elder=elder,
            action="NEED_HELP",
            response_method="voice",
            original_transcript=transcript,
        )
        return _finish(
            session,
            intent="NEED_HELP",
            category="SOS_OR_HELP",
            confidence=confidence,
            lang=lang,
            reply_text=render_reply(lang, "checkin_help_notified"),
            action_result={
                "checkin_id": chk.checkin_id,
                "status": chk.status.value,
                "help_requested": chk.help_requested,
                "notification_created": chk.notification_created,
            },
        )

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
        adult_notification_service.emit_adult_notification(
            db=db,
            elder=elder,
            event_type="SOS_TRIGGERED",
            original_transcript=transcript,
            detected_intent="SOS",
            dedupe_key=f"sos-triggered-{inc.id}",
        )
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
        adult_lang = adult_notification_service.get_adult_preferred_language(db, elder.id)
        notif = adult_notification_service.emit_adult_notification(
            db=db,
            elder=elder,
            event_type="MEDICINE_TAKEN",
            medicine_log_id=log_id,
            medicine_name=med_name,
            original_transcript=transcript,
            detected_intent="TAKEN",
            medicine_status=MedicineStatus.TAKEN.value,
            dedupe_key=f"med-taken-{log_id}",
        )
        res = medicine_service.respond_to_medicine_log(
            db=db,
            log_id=log_id,
            action="TAKEN",
            user=user,
            settings=settings,
            expected_elder_id=elder.id,
            device=device,
            response_method="voice",
            last_response_text=transcript,
            last_response_language=lang,
            last_translated_response=notif.translated_message if adult_lang else None,
        )
        session.pending_medicine_log_id = None
        session.pending_medicine_name = None
        session.last_referenced_medicine_name = med_name
        session.last_successful_action = "TAKEN"
        session.last_successful_action_at = utcnow()
        if session.active_medicine_context is not None:
            session.active_medicine_context.status = "TAKEN"
        clear_expired_or_completed_medicine_context(session, force_completed=True)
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


def _validate_and_bind_active_context(
    *,
    payload: VoiceCommandRequest,
    session: VoiceSessionState,
    elder: ElderProfile,
    db: Session,
    matched_intent: str = "UNKNOWN",
) -> None:
    """Independently verify active_medicine_log_id ownership, schedule validity, pending status, and question."""
    if payload.active_medicine_log_id is not None:
        log = db.query(MedicineLog).filter(MedicineLog.id == payload.active_medicine_log_id).first()
        if log is None:
            raise AppError(404, "MEDICINE_LOG_NOT_FOUND", "Medicine reminder log not found.")
        if log.elder_id != elder.id:
            raise AppError(403, "MEDICINE_LOG_FORBIDDEN", "Medicine reminder does not belong to this elder.")
        if log.schedule_id is not None:
            sched = db.query(Schedule).filter(Schedule.id == log.schedule_id).first()
            if sched is None or sched.elder_id != elder.id or not sched.enabled:
                raise AppError(409, "SCHEDULE_INVALID", "Medicine schedule is missing or disabled.")
        med = db.query(Medicine).filter(Medicine.id == log.medicine_id, Medicine.elder_id == elder.id).first()
        if log.status not in (MedicineStatus.PENDING, MedicineStatus.LATER, MedicineStatus.DELAYED):
            # Only reject explicit duplicate dose actions on an explicitly bound MEDICINE_PROMPT;
            # ordinary conversational questions or follow-ups recover cleanly instead of throwing 409.
            if payload.active_question == "MEDICINE_PROMPT" and matched_intent in (
                "TAKEN",
                "LATER",
                "NOT_TAKEN",
                "CONFIRM_YES",
                "CONFIRM_NO",
            ):
                raise AppError(409, "PROMPT_CLOSED", "Medicine reminder is already completed or closed.")
            if med is not None:
                session.last_referenced_medicine_name = med.name
            clear_expired_or_completed_medicine_context(session, force_completed=True)
            session.pending_medicine_log_id = None
            session.pending_medicine_name = None
            return
        session.pending_medicine_log_id = log.id
        if med is not None:
            session.pending_medicine_name = med.name
            set_active_medicine_context(
                session,
                log_id=log.id,
                medicine_name=med.name,
                dosage=med.dosage_label,
                scheduled_time_label=format_localized_clock_time(log.scheduled_for, elder.timezone, resolve_language_code(payload.locale or elder.language)) if log.scheduled_for else None,
                status=log.status.value,
            )
        if session.state == "IDLE":
            session.active_question = "MEDICINE_PROMPT"
    elif payload.active_question in ("MEDICINE_PROMPT", "CHECKIN_PROMPT") and session.state == "IDLE":
        session.active_question = payload.active_question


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
    replayed = get_replayed_response(scope, elder.id, payload.client_request_id)
    if isinstance(replayed, VoiceCommandResponse):
        return replayed

    session = get_voice_session(scope, elder.id)
    clear_expired_or_completed_medicine_context(session)
    lang = resolve_language_code(payload.locale or elder.language)
    normalized = normalize_transcript(payload.transcript)
    pre_matched = match_intent(payload.transcript, payload.locale, payload.confidence)
    pre_subintent = detect_conversational_subintent(payload.transcript)
    effective_pre_intent = (
        pre_subintent
        if pre_subintent in ("NEXT_MEDICINE", "MEDICINE_INFO") and pre_matched.intent in ("UNKNOWN", "LATER")
        else pre_matched.intent
    )

    _validate_and_bind_active_context(
        payload=payload,
        session=session,
        elder=elder,
        db=db,
        matched_intent=effective_pre_intent,
    )

    append_conversation_turn(
        session,
        role="elder",
        text=payload.transcript,
        language=lang,
        intent=pre_matched.intent,
    )

    resp = _process_voice_command_inner(
        payload=payload,
        session=session,
        elder=elder,
        user=user,
        device=device,
        db=db,
        settings=settings,
        lang=lang,
        normalized=normalized,
    )
    import logging

    logging.getLogger("eldershield.voice").info(
        "voice_dispatch elder_id=%s lang=%s active_log_id=%s intent=%s conf=%.2f clarify=%s transcript=%r normalized=%r action=%s",
        elder.id,
        lang,
        payload.active_medicine_log_id,
        resp.intent,
        resp.confidence,
        resp.needs_clarification,
        payload.transcript,
        normalized,
        resp.action_result,
    )
    store_replayed_response(scope, elder.id, payload.client_request_id, resp)
    return resp


def _process_voice_command_inner(
    *,
    payload: VoiceCommandRequest,
    session: VoiceSessionState,
    elder: ElderProfile,
    user: Optional[User],
    device: Optional[ElderDevice],
    db: Session,
    settings: Settings,
    lang: str,
    normalized: str,
) -> VoiceCommandResponse:

    matched = match_intent(payload.transcript, payload.locale, payload.confidence)
    effective_conf = min(payload.confidence, matched.confidence)
    intent = matched.intent
    llm_category: Optional[str] = None
    llm_reply_proposal: Optional[str] = None
    llm_needs_clarification = False

    if effective_conf < settings.voice_confidence_threshold and intent != "AMBIGUOUS":
        intent = "UNKNOWN"

    # Check deterministic conversational subintents (next medicine, medicine info, profile, general)
    # Also prioritize NEXT_MEDICINE / MEDICINE_INFO over generic substring LATER (e.g. "తర్వాత ఏ మందు ఉంది?")
    subintent = detect_conversational_subintent(payload.transcript) if len(normalized) >= 3 else None
    if subintent == "TODAY_MEDICINES" and intent in ("UNKNOWN", "LATER", "MEDICINE_STATUS"):
        intent = "TODAY_MEDICINES"
    elif subintent in ("NEXT_MEDICINE", "MEDICINE_INFO") and intent in ("UNKNOWN", "LATER"):
        intent = subintent
    elif subintent == "GENERAL_QUESTION" and "what can you help" in normalized:
        intent = subintent
    elif intent == "UNKNOWN" and subintent is not None:
        intent = subintent

    # If deterministic rules still returned UNKNOWN, consult local Ollama Intelligence Engine
    # (strictly bounded timeout, never executes arbitrary code, falls back safely to UNKNOWN)
    if intent == "UNKNOWN" and len(normalized) >= 3:
        active_ctx_dict = (
            {
                "medicine_name": session.active_medicine_context.medicine_name,
                "status": session.active_medicine_context.status,
                "scheduled_time_label": session.active_medicine_context.scheduled_time_label,
            }
            if session.active_medicine_context is not None
            else None
        )
        proposal = propose_intent_with_local_llm(
            transcript=payload.transcript,
            language=lang,
            conversation_state=session.state,
            pending_medicine_name=session.pending_medicine_name or session.last_referenced_medicine_name,
            conversation_history=get_recent_turns_for_prompt(session),
            current_topic=session.current_topic,
            active_medicine_context=active_ctx_dict,
            grounding_summary=_build_grounding_summary(elder, db),
        )
        if proposal is not None:
            llm_category = proposal.get("category")
            llm_reply_proposal = str(proposal.get("reply_proposal") or "").strip() or None
            llm_needs_clarification = bool(proposal.get("needs_clarification", False))
            proposed_action = proposal.get("proposed_action")
            if proposed_action in ("NAVIGATE_HOME", "NAVIGATE_BACK"):
                return _finish(
                    session,
                    intent="NAVIGATE",
                    category="APPLICATION_ACTION",
                    confidence=min(payload.confidence, float(proposal.get("confidence", 0.8))),
                    lang=lang,
                    reply_text=render_reply(lang, "navigate", destination="/elder"),
                    navigation_target="/elder",
                )
            if proposed_action in _PROPOSED_ACTION_TO_INTENT and float(proposal.get("confidence", 0.0)) >= settings.voice_confidence_threshold:
                intent = _PROPOSED_ACTION_TO_INTENT[proposed_action]
                effective_conf = min(payload.confidence, float(proposal.get("confidence", 0.8)))
            elif (
                proposal["intent"] != "UNKNOWN"
                and proposal["confidence"] >= settings.voice_confidence_threshold
            ):
                # Never allow low-confidence LLM proposal to trigger TAKEN/CONFIRM_YES
                if proposal["intent"] in ("TAKEN", "CONFIRM_YES") and proposal["confidence"] < 0.85:
                    intent = "AMBIGUOUS"
                else:
                    intent = proposal["intent"]
                    effective_conf = min(payload.confidence, proposal["confidence"])
            elif llm_category in ("ELDER_PROFILE_INFORMATION", "CLARIFICATION_REQUIRED"):
                intent = llm_category
                effective_conf = min(payload.confidence, float(proposal.get("confidence", 0.7)))

    if intent == "AMBIGUOUS":
        return _finish(
            session,
            intent="AMBIGUOUS",
            confidence=effective_conf,
            lang=lang,
            reply_text=render_reply(lang, "ambiguous_clarify"),
        )

    # Dedicated deterministic Daily Safety Check-in routing (never falls into medicine CONFIRM_NO/LATER)
    active_q = session.active_question or payload.active_question
    direct_chk = classify_checkin_response(payload.transcript, lang, active_question=active_q)
    if (
        intent not in ("SOS", "CANCEL", "CONTACT_INFO")
        and (
            (intent != "HELP" and active_q in ("CHECKIN_PROMPT", "CHECKIN_HELP_CONFIRM"))
            or direct_chk.category == "NOT_SAFE"
            or (active_q in ("CHECKIN_PROMPT", "CHECKIN_HELP_CONFIRM") and direct_chk.category in ("SAFE", "NEED_HELP", "AMBIGUOUS"))
        )
    ):
        if active_q == "CHECKIN_HELP_CONFIRM" and intent == "CONFIRM_NO":
            session.state = "IDLE"
            session.pending_action = None
            session.active_question = None
            return _finish(
                session,
                intent="CANCEL",
                category="CHECKIN_CONVERSATION",
                confidence=effective_conf,
                lang=lang,
                reply_text=render_reply(lang, "cancelled"),
            )

        if direct_chk.category == "SAFE":
            chk = checkin_service.respond_to_checkin(
                db=db,
                elder=elder,
                action="SAFE",
                response_method="voice",
                original_transcript=payload.transcript,
            )
            session.state = "IDLE"
            session.pending_action = None
            session.active_question = None
            session.last_successful_action = "SAFE"
            session.last_successful_action_at = utcnow()
            return _finish(
                session,
                intent="SAFE",
                category="CHECKIN_CONVERSATION",
                confidence=direct_chk.confidence,
                lang=lang,
                reply_text=render_reply(lang, "checkin_safe_done"),
                action_result={
                    "checkin_id": chk.checkin_id,
                    "status": chk.status.value,
                    "notification_created": chk.notification_created,
                },
            )

        if direct_chk.category == "NOT_SAFE":
            session.state = "AWAITING_CONFIRMATION"
            session.pending_action = "CHECKIN_HELP"
            session.active_question = "CHECKIN_HELP_CONFIRM"
            session.current_topic = "checkin"
            return _finish(
                session,
                intent="NOT_SAFE",
                category="CHECKIN_CONVERSATION",
                confidence=direct_chk.confidence,
                lang=lang,
                reply_text=render_reply(lang, "checkin_not_safe_confirm"),
            )

        if direct_chk.category == "NEED_HELP":
            chk = checkin_service.respond_to_checkin(
                db=db,
                elder=elder,
                action="NEED_HELP",
                response_method="voice",
                original_transcript=payload.transcript,
            )
            session.state = "IDLE"
            session.pending_action = None
            session.active_question = None
            return _finish(
                session,
                intent="NEED_HELP",
                category="SOS_OR_HELP",
                confidence=direct_chk.confidence,
                lang=lang,
                reply_text=render_reply(lang, "checkin_help_notified"),
                action_result={
                    "checkin_id": chk.checkin_id,
                    "status": chk.status.value,
                    "help_requested": chk.help_requested,
                    "notification_created": chk.notification_created,
                },
            )

        if direct_chk.category == "AMBIGUOUS":
            return _finish(
                session,
                intent="AMBIGUOUS",
                category="CLARIFICATION_REQUIRED",
                confidence=direct_chk.confidence,
                lang=lang,
                needs_clarification=True,
                reply_text=render_reply(lang, "checkin_clarify"),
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
            if session.active_question == "LATER_CONFIRM" or session.pending_action == "LATER_CONFIRM":
                med_log_id = session.pending_medicine_log_id
                session.state = "IDLE"
                session.pending_action = None
                session.active_question = None
                if med_log_id is not None:
                    res = medicine_service.respond_to_medicine_log(
                        db=db,
                        log_id=med_log_id,
                        action="LATER",
                        user=user,
                        settings=settings,
                        expected_elder_id=elder.id,
                        device=device,
                        defer_minutes=settings.medicine_followup_min,
                        response_method="voice",
                    )
                    time_str = format_localized_clock_time(
                        res.next_reminder_at or utcnow(), elder.timezone, lang
                    )
                    return _finish(
                        session,
                        intent="LATER",
                        confidence=effective_conf,
                        lang=lang,
                        reply_text=render_reply(
                            lang,
                            "medicine_later_done",
                            minutes=settings.medicine_followup_min,
                            time_str=time_str,
                        ),
                        action_result={
                            "medicine_log_id": res.medicine_log_id,
                            "status": res.status.value,
                            "next_reminder_at": res.next_reminder_at.isoformat() if res.next_reminder_at else None,
                        },
                    )
            return _execute_confirmed_action(
                session=session,
                elder=elder,
                user=user,
                device=device,
                db=db,
                settings=settings,
                lang=lang,
                confidence=effective_conf,
                transcript=payload.transcript,
            )
        if intent in ("CONFIRM_NO", "CANCEL"):
            if session.active_question == "LATER_CONFIRM" or session.pending_action == "LATER_CONFIRM":
                session.state = "AWAITING_CONFIRMATION"
                session.pending_action = "CUSTOM_TIME"
                session.active_question = "CUSTOM_TIME"
                return _finish(
                    session,
                    intent="NOT_TAKEN",
                    confidence=effective_conf,
                    lang=lang,
                    reply_text=render_reply(lang, "ask_preferred_time"),
                )
            was_taken_confirm = session.pending_action == "TAKEN"
            med_log_id = session.pending_medicine_log_id
            session.state = "IDLE"
            session.pending_action = None
            session.active_question = None
            if was_taken_confirm and med_log_id is not None:
                res = medicine_service.respond_to_medicine_log(
                    db=db,
                    log_id=med_log_id,
                    action="LATER",
                    user=user,
                    settings=settings,
                    expected_elder_id=elder.id,
                    device=device,
                    defer_minutes=settings.medicine_followup_min,
                    response_method="voice",
                )
                time_str = format_localized_clock_time(
                    res.next_reminder_at or utcnow(), elder.timezone, lang
                )
                return _finish(
                    session,
                    intent="LATER",
                    confidence=effective_conf,
                    lang=lang,
                    reply_text=render_reply(
                        lang,
                        "medicine_later_done",
                        minutes=settings.medicine_followup_min,
                        time_str=time_str,
                    ),
                    action_result={
                        "medicine_log_id": res.medicine_log_id,
                        "status": res.status.value,
                        "next_reminder_at": res.next_reminder_at.isoformat() if res.next_reminder_at else None,
                    },
                )
            return _finish(
                session,
                intent="CANCEL",
                confidence=effective_conf,
                lang=lang,
                reply_text=render_reply(lang, "cancelled"),
            )

    # Contextual short "Yes" when responding directly to an active reminder popup
    if intent == "CONFIRM_YES":
        if session.active_question == "LATER_CONFIRM" or session.pending_action == "LATER_CONFIRM":
            med_log_id = session.pending_medicine_log_id
            session.state = "IDLE"
            session.pending_action = None
            session.active_question = None
            if med_log_id is not None:
                res = medicine_service.respond_to_medicine_log(
                    db=db,
                    log_id=med_log_id,
                    action="LATER",
                    user=user,
                    settings=settings,
                    expected_elder_id=elder.id,
                    device=device,
                    defer_minutes=settings.medicine_followup_min,
                    response_method="voice",
                )
                time_str = format_localized_clock_time(
                    res.next_reminder_at or utcnow(), elder.timezone, lang
                )
                return _finish(
                    session,
                    intent="LATER",
                    confidence=effective_conf,
                    lang=lang,
                    reply_text=render_reply(
                        lang,
                        "medicine_later_done",
                        minutes=settings.medicine_followup_min,
                        time_str=time_str,
                    ),
                    action_result={
                        "medicine_log_id": res.medicine_log_id,
                        "status": res.status.value,
                        "next_reminder_at": res.next_reminder_at.isoformat() if res.next_reminder_at else None,
                    },
                )
        if (
            (session.active_question == "MEDICINE_PROMPT" or payload.active_question == "MEDICINE_PROMPT")
            and (session.pending_medicine_log_id is not None or payload.active_medicine_log_id is not None)
        ):
            if session.pending_medicine_log_id is None and payload.active_medicine_log_id is not None:
                session.pending_medicine_log_id = payload.active_medicine_log_id
            session.pending_action = "TAKEN"
            return _execute_confirmed_action(
                session=session,
                elder=elder,
                user=user,
                device=device,
                db=db,
                settings=settings,
                lang=lang,
                confidence=effective_conf,
                transcript=payload.transcript,
            )
        if session.active_question == "CHECKIN_PROMPT":
            session.active_question = None
            chk = checkin_service.respond_to_checkin(db=db, elder=elder)
            return _finish(
                session,
                intent="SAFE",
                confidence=effective_conf,
                lang=lang,
                reply_text=render_reply(lang, "checkin_safe_done"),
                action_result={"checkin_id": chk.checkin_id, "status": chk.status.value},
            )
        if session.last_intent in ("LATER", "NOT_TAKEN", "RESCHEDULE_TIME_QUERY") and session.last_referenced_medicine_time:
            return _finish(
                session,
                intent="CONFIRM_YES",
                category="MEDICINE_CONVERSATION",
                confidence=effective_conf,
                lang=lang,
                reply_text=render_reply(lang, "followup_ack_done", time_str=session.last_referenced_medicine_time),
            )
        return _finish(
            session,
            intent="AMBIGUOUS",
            confidence=effective_conf,
            lang=lang,
            reply_text=render_reply(lang, "ambiguous_clarify"),
        )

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
                transcript=payload.transcript,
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
            transcript=payload.transcript,
        )

    if intent == "HELP":
        session.state = "AWAITING_CONFIRMATION"
        session.pending_action = "SOS"
        adult_notification_service.emit_adult_notification(
            db=db,
            elder=elder,
            event_type="ELDER_HELP_REQUESTED",
            original_transcript=payload.transcript,
            detected_intent="HELP",
        )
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
                adult_notification_service.emit_adult_notification(
                    db=db,
                    elder=elder,
                    event_type="SOS_CANCELLED",
                    original_transcript=payload.transcript,
                    detected_intent="CANCEL",
                    dedupe_key=f"sos-cancelled-{inc.id}",
                )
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
            set_active_medicine_context(
                session,
                log_id=med.active_log_id,
                medicine_name=med.name,
                dosage=med.dosage_label,
                scheduled_time_label=med.next_reminder_at.strftime("%I:%M %p").lstrip("0") if getattr(med, "next_reminder_at", None) else None,
                status=med.today_status.value if med.today_status else "PENDING",
            )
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
            if session.last_referenced_medicine_name or session.last_successful_action == "TAKEN":
                med_label = session.last_referenced_medicine_name or "medicine"
                return _finish(
                    session,
                    intent="TAKEN",
                    category="MEDICINE_CONVERSATION",
                    confidence=effective_conf,
                    lang=lang,
                    reply_text=render_reply(lang, "medicine_already_taken", name=med_label),
                )
            return _finish(session, intent="TAKEN", confidence=effective_conf, lang=lang, reply_text=render_reply(lang, "medicine_none"))
        chosen = _match_medicine_in_transcript(normalized, pending)
        if chosen is None and payload.active_medicine_log_id is not None:
            chosen = next((m for m in pending if m.active_log_id == payload.active_medicine_log_id), None)
            if chosen is None:
                direct_log = (
                    db.query(MedicineLog)
                    .filter(
                        MedicineLog.id == payload.active_medicine_log_id,
                        MedicineLog.elder_id == elder.id,
                        MedicineLog.status.in_(
                            [MedicineStatus.PENDING, MedicineStatus.LATER, MedicineStatus.DELAYED]
                        ),
                    )
                    .first()
                )
                if direct_log is not None:
                    direct_med = db.query(Medicine).filter(Medicine.id == direct_log.medicine_id).first()
                    session.pending_action = "TAKEN"
                    session.pending_medicine_log_id = direct_log.id
                    session.pending_medicine_name = direct_med.name if direct_med else "medicine"
                    return _execute_confirmed_action(
                        session=session,
                        elder=elder,
                        user=user,
                        device=device,
                        db=db,
                        settings=settings,
                        lang=lang,
                        confidence=effective_conf,
                        transcript=payload.transcript,
                    )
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
        if (
            (payload.active_medicine_log_id is not None and chosen.active_log_id == payload.active_medicine_log_id)
            or payload.active_question == "MEDICINE_PROMPT"
        ):
            session.pending_action = "TAKEN"
            session.pending_medicine_log_id = chosen.active_log_id
            session.pending_medicine_name = chosen.name
            return _execute_confirmed_action(
                session=session,
                elder=elder,
                user=user,
                device=device,
                db=db,
                settings=settings,
                lang=lang,
                confidence=effective_conf,
                transcript=payload.transcript,
            )
        session.state = "AWAITING_CONFIRMATION"
        session.pending_action = "TAKEN"
        session.active_question = "TAKEN_CONFIRM"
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
        preferred_log_id = payload.active_medicine_log_id or session.pending_medicine_log_id
        target = next(
            (m for m in pending if m.active_log_id == preferred_log_id),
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
        defer_mins = settings.medicine_followup_min
        notif = adult_notification_service.emit_adult_notification(
            db=db,
            elder=elder,
            event_type="MEDICINE_NOT_TAKEN",
            medicine_log_id=target.active_log_id,
            medicine_name=target.name,
            original_transcript=payload.transcript,
            detected_intent="NOT_TAKEN",
            medicine_status="NOT_TAKEN",
            next_reminder_minutes=defer_mins,
            dedupe_key=f"med-not-taken-{target.active_log_id}-{int(utcnow().timestamp() // 60)}",
        )
        res = medicine_service.respond_to_medicine_log(
            db=db,
            log_id=target.active_log_id,
            action="NOT_TAKEN",
            user=user,
            settings=settings,
            expected_elder_id=elder.id,
            device=device,
            defer_minutes=defer_mins,
            response_method="voice",
            delivery_status_override="not_taken",
            last_response_text=payload.transcript,
            last_response_language=lang,
            last_translated_response=notif.translated_message,
        )
        time_str = format_localized_clock_time(
            res.next_reminder_at or utcnow(), elder.timezone, lang
        )
        session.pending_medicine_log_id = target.active_log_id
        session.pending_medicine_name = target.name
        session.last_referenced_medicine_name = target.name
        session.last_referenced_medicine_time = time_str
        set_active_medicine_context(
            session,
            log_id=target.active_log_id,
            medicine_name=target.name,
            dosage=target.dosage_label,
            scheduled_time_label=time_str,
            status="LATER",
        )
        session.state = "IDLE"
        session.pending_action = "LATER_CONFIRM"
        session.active_question = "LATER_CONFIRM"
        session.pending_medicine_log_id = target.active_log_id
        session.pending_medicine_name = target.name
        session.state = "IDLE"
        session.pending_action = "LATER_CONFIRM"
        session.active_question = "LATER_CONFIRM"
        return _finish(
            session,
            intent="NOT_TAKEN",
            category="MEDICINE_CONVERSATION",
            confidence=effective_conf,
            lang=lang,
            needs_clarification=False,
            reply_text=render_reply(
                lang,
                "not_taken_followup",
                name=target.name,
                minutes=defer_mins,
                time_str=time_str,
            ),
            action_result={
                "medicine_log_id": res.medicine_log_id,
                "status": res.status.value,
                "next_reminder_at": res.next_reminder_at.isoformat() if res.next_reminder_at else None,
                "next_reminder_local_time": time_str,
                "notification_created": True,
            },
        )

    if intent in ("LATER", "CONFIRM_NO"):
        pending = _pending_medicines(elder, db)
        preferred_log_id = payload.active_medicine_log_id or session.pending_medicine_log_id
        target = next(
            (m for m in pending if m.active_log_id == preferred_log_id),
            pending[0] if pending else None,
        )
        if target is None or target.active_log_id is None:
            return _finish(session, intent="LATER", confidence=effective_conf, lang=lang, reply_text=render_reply(lang, "medicine_none"))
        custom_mins = extract_delay_minutes(normalized)
        defer_mins = custom_mins if custom_mins is not None else settings.medicine_followup_min
        event_type = "MEDICINE_NOT_TAKEN" if intent == "CONFIRM_NO" else "MEDICINE_LATER"
        notif = adult_notification_service.emit_adult_notification(
            db=db,
            elder=elder,
            event_type=event_type,
            medicine_log_id=target.active_log_id,
            medicine_name=target.name,
            original_transcript=payload.transcript,
            detected_intent="NOT_TAKEN" if intent == "CONFIRM_NO" else "LATER",
            medicine_status="NOT_TAKEN" if intent == "CONFIRM_NO" else MedicineStatus.LATER.value,
            next_reminder_minutes=defer_mins,
            dedupe_key=f"med-later-{target.active_log_id}-{int(utcnow().timestamp() // 60)}",
        )
        res = medicine_service.respond_to_medicine_log(
            db=db,
            log_id=target.active_log_id,
            action="NOT_TAKEN" if intent == "CONFIRM_NO" else "LATER",
            user=user,
            settings=settings,
            expected_elder_id=elder.id,
            device=device,
            defer_minutes=defer_mins,
            response_method="voice",
            delivery_status_override="not_taken" if intent == "CONFIRM_NO" else "deferred",
            last_response_text=payload.transcript,
            last_response_language=lang,
            last_translated_response=notif.translated_message,
        )
        time_str = format_localized_clock_time(
            res.next_reminder_at or utcnow(), elder.timezone, lang
        )
        session.pending_medicine_log_id = target.active_log_id
        session.pending_medicine_name = target.name
        session.last_referenced_medicine_name = target.name
        session.last_referenced_medicine_time = time_str
        set_active_medicine_context(
            session,
            log_id=target.active_log_id,
            medicine_name=target.name,
            dosage=target.dosage_label,
            scheduled_time_label=time_str,
            status="LATER",
        )
        reply_key = "not_taken_followup" if intent == "CONFIRM_NO" else "medicine_later_done"
        if intent == "CONFIRM_NO":
            session.state = "IDLE"
            session.pending_action = "LATER_CONFIRM"
            session.active_question = "LATER_CONFIRM"
            session.pending_medicine_log_id = target.active_log_id
            session.pending_medicine_name = target.name
        else:
            session.state = "IDLE"
            session.pending_action = None
            session.active_question = None
        return _finish(
            session,
            intent="NOT_TAKEN" if intent == "CONFIRM_NO" else "LATER",
            confidence=effective_conf,
            lang=lang,
            reply_text=render_reply(
                lang,
                reply_key,
                name=target.name,
                minutes=defer_mins,
                time_str=time_str,
            ),
            action_result={
                "medicine_log_id": res.medicine_log_id,
                "status": res.status.value,
                "next_reminder_at": res.next_reminder_at.isoformat() if res.next_reminder_at else None,
                "next_reminder_local_time": time_str,
            },
        )

    if intent == "SAFE":
        chk = checkin_service.respond_to_checkin(
            db=db,
            elder=elder,
            action="SAFE",
            response_method="voice",
            original_transcript=payload.transcript,
        )
        return _finish(
            session,
            intent="SAFE",
            category="CHECKIN_CONVERSATION",
            confidence=effective_conf,
            lang=lang,
            reply_text=render_reply(lang, "checkin_safe_done"),
            action_result={
                "checkin_id": chk.checkin_id,
                "status": chk.status.value,
                "notification_created": chk.notification_created,
            },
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

    if intent == "MEDICINE_REFUSAL":
        med_label = session.pending_medicine_name or session.last_referenced_medicine_name or "your medicine"
        return _finish(
            session,
            intent="MEDICINE_REFUSAL",
            category="MEDICINE_CONVERSATION",
            confidence=effective_conf,
            lang=lang,
            needs_clarification=True,
            reply_text=render_reply(lang, "medicine_refusal_clarify", name=med_label),
        )

    if intent == "RESCHEDULE_TIME_QUERY":
        if session.last_referenced_medicine_time:
            return _finish(
                session,
                intent="RESCHEDULE_TIME_QUERY",
                category="MEDICINE_CONVERSATION",
                confidence=effective_conf,
                lang=lang,
                reply_text=render_reply(lang, "reschedule_time_answer", time_str=session.last_referenced_medicine_time),
                action_result={"next_reminder_local_time": session.last_referenced_medicine_time},
            )
        intent = "NEXT_MEDICINE"

    if intent == "CONFIRM_YES" and session.last_intent in ("LATER", "NOT_TAKEN", "RESCHEDULE_TIME_QUERY") and session.last_referenced_medicine_time:
        return _finish(
            session,
            intent="CONFIRM_YES",
            category="MEDICINE_CONVERSATION",
            confidence=effective_conf,
            lang=lang,
            reply_text=render_reply(lang, "followup_ack_done", time_str=session.last_referenced_medicine_time),
        )

    if intent == "TODAY_MEDICINES":
        meds = medicine_service.list_medicines_with_today_status(elder=elder, db=db).items
        if not meds:
            return _finish(
                session,
                intent="TODAY_MEDICINES",
                category="MEDICINE_CONVERSATION",
                confidence=effective_conf,
                lang=lang,
                reply_text=render_reply(lang, "next_medicine_none"),
            )
        names = ", ".join(m.name for m in meds)
        set_active_medicine_context(
            session,
            log_id=meds[0].active_log_id,
            medicine_name=meds[0].name,
            dosage=meds[0].dosage_label,
            status=meds[0].today_status.value if meds[0].today_status else "PENDING",
        )
        return _finish(
            session,
            intent="TODAY_MEDICINES",
            category="MEDICINE_CONVERSATION",
            confidence=effective_conf,
            lang=lang,
            reply_text=render_reply(lang, "today_medicines_summary", count=len(meds), names=names),
            action_result={"medicines": [{"name": m.name, "dosage": m.dosage_label} for m in meds]},
        )

    if intent == "CHECKIN_STATUS":
        if "miss" in normalized.lower():
            return _finish(
                session,
                intent="CHECKIN_STATUS",
                category="CHECKIN_CONVERSATION",
                confidence=effective_conf,
                lang=lang,
                reply_text=render_reply(lang, "checkin_missed_info"),
            )
        chk = checkin_service.get_today_checkin_status(elder=elder, db=db)
        key = "checkin_status_safe" if chk.status == "SAFE" else "checkin_status_pending"
        return _finish(
            session,
            intent="CHECKIN_STATUS",
            category="CHECKIN_CONVERSATION",
            confidence=effective_conf,
            lang=lang,
            reply_text=render_reply(lang, key),
            action_result={"checkin_status": chk.status},
        )

    if intent == "FEELING_TIRED":
        session.state = "AWAITING_CONFIRMATION"
        session.pending_action = "HELP"
        session.active_question = "SOS_CONFIRM"
        session.current_topic = "general"
        return _finish(
            session,
            intent="FEELING_TIRED",
            category="GENERAL_CONVERSATION",
            confidence=effective_conf,
            lang=lang,
            needs_clarification=False,
            reply_text=render_reply(lang, "feeling_tired_empathetic"),
        )

    if intent == "NEXT_MEDICINE":
        pending = _pending_medicines(elder, db)
        if pending:
            nxt = pending[0]
            sched_dt = getattr(nxt, "next_reminder_at", None) or utcnow()
            time_str = format_localized_clock_time(sched_dt, elder.timezone, lang)
            set_active_medicine_context(
                session,
                log_id=nxt.active_log_id,
                medicine_name=nxt.name,
                dosage=nxt.dosage_label,
                scheduled_time_label=time_str,
                status=nxt.today_status.value if nxt.today_status else "PENDING",
            )
            return _finish(
                session,
                intent="NEXT_MEDICINE",
                category="MEDICINE_CONVERSATION",
                confidence=effective_conf,
                lang=lang,
                reply_text=render_reply(lang, "next_medicine_scheduled", name=nxt.name, time_str=time_str),
                action_result={"medicine_name": nxt.name, "time": time_str},
            )
        # Check upcoming PENDING/LATER logs (including next-day boundary) before enabled schedules
        upcoming_log = (
            db.query(MedicineLog)
            .filter(
                MedicineLog.elder_id == elder.id,
                MedicineLog.status.in_(
                    [MedicineStatus.PENDING, MedicineStatus.LATER, MedicineStatus.DELAYED]
                ),
                MedicineLog.scheduled_for >= utcnow(),
            )
            .order_by(MedicineLog.scheduled_for.asc(), MedicineLog.id.asc())
            .first()
        )
        if upcoming_log is not None:
            med_row = db.query(Medicine).filter(Medicine.id == upcoming_log.medicine_id, Medicine.elder_id == elder.id).first()
            if med_row is not None:
                sched_dt = upcoming_log.next_reminder_at or upcoming_log.scheduled_for
                t_str = format_localized_clock_time(sched_dt, elder.timezone, lang)
                session.last_referenced_medicine_name = med_row.name
                session.last_referenced_medicine_time = t_str
                return _finish(
                    session,
                    intent="NEXT_MEDICINE",
                    category="MEDICINE_CONVERSATION",
                    confidence=effective_conf,
                    lang=lang,
                    reply_text=render_reply(lang, "next_medicine_scheduled", name=med_row.name, time_str=t_str),
                    action_result={"medicine_name": med_row.name, "time": t_str},
                )
        next_sched = (
            db.query(Schedule)
            .filter(
                Schedule.elder_id == elder.id,
                Schedule.medicine_id.is_not(None),
                Schedule.enabled.is_(True),
            )
            .order_by(Schedule.scheduled_time.asc())
            .first()
        )
        if next_sched is not None and next_sched.medicine_id is not None:
            med_row = db.query(Medicine).filter(Medicine.id == next_sched.medicine_id, Medicine.elder_id == elder.id).first()
            if med_row is not None:
                session.last_referenced_medicine_name = med_row.name
                session.last_referenced_medicine_time = next_sched.scheduled_time
                return _finish(
                    session,
                    intent="NEXT_MEDICINE",
                    category="MEDICINE_CONVERSATION",
                    confidence=effective_conf,
                    lang=lang,
                    reply_text=render_reply(lang, "next_medicine_scheduled", name=med_row.name, time_str=next_sched.scheduled_time),
                    action_result={"medicine_name": med_row.name, "time": next_sched.scheduled_time},
                )
        return _finish(
            session,
            intent="NEXT_MEDICINE",
            category="MEDICINE_CONVERSATION",
            confidence=effective_conf,
            lang=lang,
            reply_text=render_reply(lang, "next_medicine_none"),
        )

    if intent == "MEDICINE_INFO":
        followup = resolve_followup_reference(session, payload.transcript)
        if followup and followup.get("medicine_name"):
            return _finish(
                session,
                intent="MEDICINE_INFO",
                category="MEDICINE_CONVERSATION",
                confidence=effective_conf,
                lang=lang,
                reply_text=render_reply(lang, "medicine_purpose_unknown", name=followup["medicine_name"]),
            )
        meds = db.query(Medicine).filter(Medicine.elder_id == elder.id).order_by(Medicine.id.asc()).all()
        if meds:
            names = ", ".join(m.name for m in meds)
            session.last_referenced_medicine_name = meds[0].name
            return _finish(
                session,
                intent="MEDICINE_INFO",
                category="MEDICINE_CONVERSATION",
                confidence=effective_conf,
                lang=lang,
                reply_text=render_reply(lang, "medicine_info_list", names=names),
            )
        return _finish(
            session,
            intent="MEDICINE_INFO",
            category="MEDICINE_CONVERSATION",
            confidence=effective_conf,
            lang=lang,
            reply_text=render_reply(lang, "medicine_none"),
        )

    if intent in ("ELDER_PROFILE_INFO", "ELDER_PROFILE_INFORMATION"):
        lang_name = _LANG_DISPLAY.get(lang, lang)
        return _finish(
            session,
            intent="ELDER_PROFILE_INFO",
            category="ELDER_PROFILE_INFORMATION",
            confidence=effective_conf,
            lang=lang,
            reply_text=render_reply(lang, "elder_profile_info", elder_name=elder.display_name, language_name=lang_name),
        )

    if intent == "GENERAL_QUESTION":
        lowered = normalized.lower()
        if "how are you" in lowered or "ఎలా ఉన్నారు" in lowered or "कैसे" in lowered or "எப்படி" in lowered:
            reply = render_reply(lang, "general_how_are_you")
        elif "appointment" in lowered:
            reply = render_reply(lang, "general_no_appointment")
        elif "help" in lowered or "what can you" in lowered or "సహాయం" in lowered or "मदद" in lowered or "உதவி" in lowered:
            reply = render_reply(lang, "general_capabilities")
        elif "did not understand" in lowered or "explain" in lowered or "అర్థం కాలేదు" in lowered:
            reply = session.last_reply_text or render_reply(lang, "general_capabilities")
        elif llm_reply_proposal:
            reply = llm_reply_proposal
        else:
            reply = render_reply(lang, "general_capabilities")
        session.current_topic = "general"
        return _finish(
            session,
            intent="GENERAL_QUESTION",
            category="GENERAL_CONVERSATION",
            confidence=effective_conf,
            lang=lang,
            needs_clarification=False,
            reply_text=reply,
        )

    if intent == "CLARIFICATION_REQUIRED":
        return _finish(
            session,
            intent="CLARIFICATION_REQUIRED",
            category="CLARIFICATION_REQUIRED",
            confidence=effective_conf,
            lang=lang,
            needs_clarification=True,
            reply_text=llm_reply_proposal or render_reply(lang, "unknown"),
        )

    return _finish(
        session,
        intent="UNKNOWN",
        category=llm_category or "UNKNOWN",
        confidence=effective_conf,
        lang=lang,
        needs_clarification=True if llm_needs_clarification else None,
        reply_text=llm_reply_proposal or render_reply(lang, "unknown"),
    )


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
