"""Phase 6 tests: continuous conversation, 10-min follow-up, translation, and Adult notifications."""

from datetime import timedelta

from fastapi.testclient import TestClient

from app.config import Settings
from app.core.time import utcnow
from app.models import AdultNotification, ElderProfile, Medicine, MedicineLog, MedicineStatus, Schedule
from app.services import medicine_service
from app.services.voice.conversation_manager import clear_all_voice_sessions
from app.services.voice.intent_engine import match_intent
from app.services.voice.translator import translate_elder_response


def test_phase6_multilingual_medicine_intents() -> None:
    # TAKEN
    for phrase, loc in (
        ("తీసుకున్నాను", "te-IN"),
        ("అవును, తీసుకున్నాను", "te-IN"),
        ("दवा ले ली", "hi-IN"),
        ("हाँ, मैंने ले ली", "hi-IN"),
        ("எடுத்துக்கொண்டேன்", "ta-IN"),
        ("ஆம், எடுத்துக்கொண்டேன்", "ta-IN"),
        ("Yes, I took it.", "en-IN"),
        ("Already taken.", "en-IN"),
    ):
        assert match_intent(phrase, loc).intent == "TAKEN", phrase

    # NOT_TAKEN
    for phrase, loc in (
        ("ఇంకా తీసుకోలేదు", "te-IN"),
        ("ఇంకా మందు వేయలేదు", "te-IN"),
        ("अभी नहीं ली", "hi-IN"),
        ("मैंने अभी दवा नहीं ली", "hi-IN"),
        ("இன்னும் எடுக்கவில்லை", "ta-IN"),
        ("மருந்து இன்னும் எடுக்கவில்லை", "ta-IN"),
        ("Not yet.", "en-IN"),
        ("I haven't taken it.", "en-IN"),
    ):
        assert match_intent(phrase, loc).intent == "NOT_TAKEN", phrase

    # LATER
    for phrase, loc in (
        ("తర్వాత గుర్తు చేయి", "te-IN"),
        ("కొద్దిసేపటి తర్వాత", "te-IN"),
        ("बाद में याद दिलाना", "hi-IN"),
        ("थोड़ी देर बाद", "hi-IN"),
        ("பிறகு நினைவூட்டுங்கள்", "ta-IN"),
        ("சிறிது நேரம் கழித்து", "ta-IN"),
        ("Remind me later.", "en-IN"),
        ("In a little while.", "en-IN"),
    ):
        assert match_intent(phrase, loc).intent == "LATER", phrase


def test_phase6_translation_service_pairs_and_fallback() -> None:
    pairs = [
        ("te", "en", "ఇంకా తీసుకోలేదు."),
        ("hi", "en", "अभी नहीं ली।"),
        ("ta", "en", "இன்னும் எடுக்கவில்லை."),
        ("en", "te", "I haven't taken it."),
        ("en", "hi", "I haven't taken it."),
        ("en", "ta", "I haven't taken it."),
    ]
    for src, tgt, orig in pairs:
        res = translate_elder_response(
            event_type="MEDICINE_NOT_TAKEN",
            elder_language=src,
            adult_language=tgt,
            original_transcript=orig,
            medicine_name="Gas Tablet",
            next_reminder_minutes=10,
            use_llm_for_freeform=False,
        )
        assert res.translation_available is True
        assert "Gas Tablet" in res.translated_text
        assert "10" in res.translated_text

    # Freeform translation failure fallback preserves notification safely
    fallback = translate_elder_response(
        event_type="CUSTOM_UNSUPPORTED_EVENT",
        elder_language="te",
        adult_language="en",
        original_transcript="నాకు కొంచెం తలనొప్పిగా ఉంది",
        use_llm_for_freeform=False,
    )
    assert fallback.translation_available is False
    assert len(fallback.translated_text) > 0


def test_phase6_full_conversation_10min_followup_and_adult_notifications(
    client_no_scheduler: TestClient, db_session
) -> None:
    clear_all_voice_sessions()

    elder = db_session.query(ElderProfile).first()
    assert elder is not None
    elder.language = "te"
    med = db_session.query(Medicine).filter(Medicine.elder_id == elder.id).first()
    assert med is not None
    sched = db_session.query(Schedule).filter(Schedule.medicine_id == med.id).first()
    assert sched is not None

    log = (
        db_session.query(MedicineLog)
        .filter(MedicineLog.elder_id == elder.id, MedicineLog.medicine_id == med.id)
        .first()
    )
    if log is None:
        log = MedicineLog(
            elder_id=elder.id,
            medicine_id=med.id,
            schedule_id=sched.id,
            status=MedicineStatus.PENDING,
            scheduled_for=utcnow(),
        )
        db_session.add(log)
    else:
        log.status = MedicineStatus.PENDING
        log.next_reminder_at = None
    db_session.commit()

    # 1. Elder says "ఇంకా తీసుకోలేదు." -> schedules 10-min follow-up, keeps unresolved, notifies Adult in English
    r1 = client_no_scheduler.post(
        "/api/voice/command",
        json={
            "transcript": "ఇంకా తీసుకోలేదు.",
            "locale": "te-IN",
            "elder_id": elder.id,
            "active_medicine_log_id": log.id,
            "active_question": "MEDICINE_PROMPT",
        },
    )
    assert r1.status_code == 200
    assert r1.json()["intent"] == "NOT_TAKEN"
    assert "10" in r1.json()["reply_text"]

    db_session.refresh(log)
    assert log.status == MedicineStatus.PENDING
    assert log.delivery_status == "not_taken"
    assert log.next_reminder_at is not None
    assert log.last_response_text == "ఇంకా తీసుకోలేదు."
    assert log.last_response_language == "te"
    assert abs((log.next_reminder_at - log.responded_at) - timedelta(minutes=10)) < timedelta(seconds=2)

    # 2. Adult notification exists in English with original Telugu transcript preserved
    notifs = client_no_scheduler.get(f"/api/elders/{elder.id}/notifications")
    assert notifs.status_code == 200
    items = notifs.json()["items"]
    assert len(items) >= 1
    first_notif = items[0]
    assert first_notif["event_type"] == "MEDICINE_NOT_TAKEN"
    assert first_notif["original_transcript"] == "ఇంకా తీసుకోలేదు."
    assert first_notif["adult_language"] == "en"
    assert "10" in first_notif["translated_message"]
    assert notifs.json()["unread_count"] >= 1

    # Mark read works
    r_read = client_no_scheduler.post(f"/api/elders/{elder.id}/notifications/{first_notif['id']}/read")
    assert r_read.status_code == 200
    assert r_read.json()["is_read"] is True

    # 3. 10 minutes later, scheduler tick transitions the SAME log back to PENDING
    future_now = log.next_reminder_at + timedelta(seconds=5)
    touched = medicine_service.tick(
        db=db_session,
        now=future_now,
        settings=Settings(_env_file=None, medicine_later_min=10, medicine_no_response_sec=30),
    )
    assert log.id in touched
    db_session.refresh(log)
    assert log.status == MedicineStatus.PENDING

    # 4. Elder says "అవును, తీసుకున్నాను." -> records TAKEN, cancels follow-up, notifies Adult
    r2 = client_no_scheduler.post(
        "/api/voice/command",
        json={
            "transcript": "అవును, తీసుకున్నాను.",
            "locale": "te-IN",
            "elder_id": elder.id,
            "active_medicine_log_id": log.id,
            "active_question": "MEDICINE_PROMPT",
        },
    )
    assert r2.status_code == 200
    assert r2.json()["intent"] == "TAKEN"
    db_session.refresh(log)
    assert log.status == MedicineStatus.TAKEN
    assert log.next_reminder_at is None

    notifs_after = client_no_scheduler.get(f"/api/elders/{elder.id}/notifications").json()["items"]
    assert notifs_after[0]["event_type"] == "MEDICINE_TAKEN"
    assert notifs_after[0]["original_transcript"] == "అవును, తీసుకున్నాను."

    # 5. Cross-elder notification isolation: another elder cannot be read
    other_elder = ElderProfile(display_name="Isolated Elder", language="en", timezone="Asia/Kolkata")
    db_session.add(other_elder)
    db_session.commit()
    r_cross = client_no_scheduler.get(f"/api/elders/{other_elder.id}/notifications")
    assert r_cross.status_code in (401, 403)


def test_phase6a_elder_device_blocked_from_notifications_adult_cancel_and_sos_interrupt(
    client_no_scheduler: TestClient, db_session
) -> None:
    from app.config import get_settings
    from app.core.security import hash_token
    from app.models import ElderDevice
    from app.services.pairing_service import _issue_elder_device_session

    clear_all_voice_sessions()
    elder = db_session.query(ElderProfile).first()
    assert elder is not None

    dev = ElderDevice(
        elder_id=elder.id,
        device_identifier="phase6a-device-1",
        device_name="Elder Phone",
        session_token_hash=hash_token("pending"),
        refresh_token_hash=hash_token("pending-refresh"),
        is_active=True,
    )
    db_session.add(dev)
    db_session.flush()
    issued = _issue_elder_device_session(
        device=dev, elder=elder, settings=get_settings(), db=db_session
    )
    dev_jwt = issued.access_token

    med = db_session.query(Medicine).filter(Medicine.elder_id == elder.id).first()
    sched = db_session.query(Schedule).filter(Schedule.medicine_id == med.id).first()
    log = MedicineLog(
        elder_id=elder.id,
        medicine_id=med.id,
        schedule_id=sched.id,
        status=MedicineStatus.PENDING,
        scheduled_for=utcnow() + timedelta(minutes=1),
    )
    db_session.add(log)
    db_session.commit()

    # 1. Elder device token must be rejected (403 ADULT_ONLY) on Adult notifications
    r_dev_notif = client_no_scheduler.get(
        f"/api/elders/{elder.id}/notifications",
        headers={"Authorization": f"Bearer {dev_jwt}"},
    )
    assert r_dev_notif.status_code == 403
    assert r_dev_notif.json()["code"] == "ADULT_ONLY"

    # 2. Elder device cannot call CANCEL_FOLLOWUP
    r_dev_cancel = client_no_scheduler.post(
        f"/api/medicines/{log.id}/respond",
        json={"action": "CANCEL_FOLLOWUP"},
        headers={"Authorization": f"Bearer {dev_jwt}"},
    )
    assert r_dev_cancel.status_code == 403

    # 3. Adult can cancel pending follow-up without marking TAKEN
    r_adult_cancel = client_no_scheduler.post(
        f"/api/medicines/{log.id}/respond",
        json={"action": "CANCEL_FOLLOWUP"},
    )
    assert r_adult_cancel.status_code == 200
    db_session.refresh(log)
    assert log.status == MedicineStatus.MISSED_UNCONFIRMED
    assert log.next_reminder_at is None

    # 4. SOS & HELP interrupt ordinary medicine conversation (AWAITING_CONFIRMATION)
    log2 = MedicineLog(
        elder_id=elder.id,
        medicine_id=med.id,
        schedule_id=sched.id,
        status=MedicineStatus.PENDING,
        scheduled_for=utcnow() + timedelta(minutes=2),
    )
    db_session.add(log2)
    db_session.commit()

    # Put session into AWAITING_CONFIRMATION for medicine
    r_med = client_no_scheduler.post(
        "/api/voice/command",
        json={"transcript": "తీసుకున్నాను", "locale": "te-IN", "elder_id": elder.id},
    )
    assert r_med.status_code == 200
    assert r_med.json()["state"] == "AWAITING_CONFIRMATION"

    # HELP interrupts medicine confirmation
    r_help = client_no_scheduler.post(
        "/api/voice/command",
        json={"transcript": "నాకు సహాయం కావాలి", "locale": "te-IN", "elder_id": elder.id},
    )
    assert r_help.status_code == 200
    assert r_help.json()["intent"] == "HELP"

    # SOS interrupts immediately
    r_sos = client_no_scheduler.post(
        "/api/voice/command",
        json={"transcript": "ఎమర్జెన్సీ", "locale": "te-IN", "elder_id": elder.id},
    )
    assert r_sos.status_code == 200
    assert r_sos.json()["intent"] == "SOS"
    assert r_sos.json()["state"] == "SOS_ACTIVE"
