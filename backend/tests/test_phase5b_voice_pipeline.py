"""Phase 5B tests: Telugu/multilingual intent context, active_question safety, and diagnostics."""

from fastapi.testclient import TestClient

from app.core.time import utcnow
from app.models import ElderProfile, Medicine, MedicineLog, MedicineStatus, Schedule, ScheduleKind
from app.services.voice.conversation_manager import clear_all_voice_sessions
from app.services.voice.diagnostics import clear_voice_diagnostics
from app.services.voice.intent_engine import match_intent


def test_phase5b_telugu_hindi_tamil_english_intents() -> None:
    # Telugu TAKEN
    for phrase in (
        "తీసుకున్నాను",
        "వేసుకున్నాను",
        "అవును, తీసుకున్నాను",
        "మందు తీసుకున్నాను",
        "ఇప్పటికే తీసుకున్నాను",
    ):
        assert match_intent(phrase, "te-IN").intent == "TAKEN", phrase

    # Telugu NOT_TAKEN
    for phrase in ("ఇంకా తీసుకోలేదు", "తీసుకోలేదు", "ఇంకా వేయలేదు"):
        assert match_intent(phrase, "te-IN").intent == "NOT_TAKEN", phrase
    assert match_intent("లేదు", "te-IN").intent == "CONFIRM_NO"

    # Telugu LATER
    for phrase in ("తర్వాత గుర్తు చేయి", "తర్వాత తీసుకుంటాను", "కొద్దిసేపటి తర్వాత"):
        assert match_intent(phrase, "te-IN").intent == "LATER", phrase

    # Clarification
    for phrase, loc in (("ఏ మందు?", "te-IN"), ("ఏ టాబ్లెట్?", "te-IN"), ("Which medicine?", "en-IN")):
        assert match_intent(phrase, loc).intent == "MEDICINE_STATUS", phrase

    # Hindi, Tamil, English parity
    assert match_intent("मैंने दवा ले ली", "hi-IN").intent == "TAKEN"
    assert match_intent("अभी नहीं ली", "hi-IN").intent == "NOT_TAKEN"
    assert match_intent("बाद में याद दिलाओ", "hi-IN").intent == "LATER"

    assert match_intent("மருந்து சாப்பிட்டேன்", "ta-IN").intent == "TAKEN"
    assert match_intent("இன்னும் எடுக்கவில்லை", "ta-IN").intent == "NOT_TAKEN"
    assert match_intent("பிறகு நினைவூட்டு", "ta-IN").intent == "LATER"

    assert match_intent("I took my medicine", "en-IN").intent == "TAKEN"
    assert match_intent("I haven't taken it", "en-IN").intent == "NOT_TAKEN"
    assert match_intent("Remind me later", "en-IN").intent == "LATER"


def test_phase5b_contextual_avunu_and_active_reminder(client_no_scheduler: TestClient, db_session) -> None:
    clear_all_voice_sessions()
    clear_voice_diagnostics()

    elder = db_session.query(ElderProfile).first()
    assert elder is not None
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
    db_session.commit()

    # 1. "అవును" with NO active question must NOT mark TAKEN
    r_idle = client_no_scheduler.post(
        "/api/voice/command",
        json={"transcript": "అవును", "locale": "te-IN", "elder_id": elder.id},
    )
    assert r_idle.status_code == 200
    assert r_idle.json()["intent"] == "AMBIGUOUS"
    db_session.refresh(log)
    assert log.status == MedicineStatus.PENDING

    # 2. "ఇంకా తీసుకోలేదు" -> NOT_TAKEN, then "అవును" -> LATER (NEVER TAKEN!)
    r_not = client_no_scheduler.post(
        "/api/voice/command",
        json={
            "transcript": "ఇంకా తీసుకోలేదు",
            "locale": "te-IN",
            "elder_id": elder.id,
            "active_medicine_log_id": log.id,
            "active_question": "MEDICINE_PROMPT",
        },
    )
    assert r_not.status_code == 200
    assert r_not.json()["intent"] == "NOT_TAKEN"

    r_yes_later = client_no_scheduler.post(
        "/api/voice/command",
        json={"transcript": "అవును", "locale": "te-IN", "elder_id": elder.id},
    )
    assert r_yes_later.status_code == 200
    assert r_yes_later.json()["intent"] == "LATER"
    db_session.refresh(log)
    assert log.status == MedicineStatus.LATER

    # 3. Direct "తీసుకున్నాను" with active_medicine_log_id records TAKEN immediately
    r_taken = client_no_scheduler.post(
        "/api/voice/command",
        json={
            "transcript": "తీసుకున్నాను",
            "locale": "te-IN",
            "elder_id": elder.id,
            "active_medicine_log_id": log.id,
            "active_question": "MEDICINE_PROMPT",
        },
    )
    assert r_taken.status_code == 200
    assert r_taken.json()["intent"] == "TAKEN"
    assert r_taken.json()["requires_confirmation"] is False
    db_session.refresh(log)
    assert log.status == MedicineStatus.TAKEN

    # 4. Diagnostics endpoint records and returns structured events
    d_post = client_no_scheduler.post(
        "/api/voice/diagnostics",
        json={
            "elder_id": elder.id,
            "language": "te",
            "schedule_id": sched.id,
            "reminder_triggered": True,
            "popup_displayed": True,
            "tts_provider": "mms_tts_te",
            "tts_playback_started": True,
            "transcript": "తీసుకున్నాను",
            "intent": "TAKEN",
            "action_executed": True,
            "response_language": "te",
        },
    )
    assert d_post.status_code == 200
    d_get = client_no_scheduler.get(f"/api/voice/diagnostics?elder_id={elder.id}")
    assert d_get.status_code == 200
    assert len(d_get.json()["items"]) == 1
    assert d_get.json()["items"][0]["intent"] == "TAKEN"


def test_phase5c_security_ownership_schedule_duplicate_and_replay(
    client_no_scheduler: TestClient, db_session
) -> None:
    clear_all_voice_sessions()

    elder1 = db_session.query(ElderProfile).first()
    assert elder1 is not None

    # Create a second elder with its own medicine/schedule/log
    elder2 = ElderProfile(display_name="Other Elder", language="te", timezone="Asia/Kolkata")
    db_session.add(elder2)
    db_session.flush()
    med2 = Medicine(elder_id=elder2.id, name="Other Med", dosage_label="1 tab")
    db_session.add(med2)
    db_session.flush()
    sched2 = Schedule(
        elder_id=elder2.id,
        medicine_id=med2.id,
        kind=ScheduleKind.MEDICINE,
        scheduled_time="09:00",
        enabled=True,
    )
    db_session.add(sched2)
    db_session.flush()
    log2 = MedicineLog(
        elder_id=elder2.id,
        medicine_id=med2.id,
        schedule_id=sched2.id,
        status=MedicineStatus.PENDING,
        scheduled_for=utcnow(),
    )
    db_session.add(log2)
    db_session.commit()

    # 1. Cross-elder active_medicine_log_id must be rejected with 403
    r_idor = client_no_scheduler.post(
        "/api/voice/command",
        json={
            "transcript": "తీసుకున్నాను",
            "locale": "te-IN",
            "elder_id": elder1.id,
            "active_medicine_log_id": log2.id,
            "active_question": "MEDICINE_PROMPT",
        },
    )
    assert r_idor.status_code == 403
    assert r_idor.json()["code"] == "MEDICINE_LOG_FORBIDDEN"

    # 2. Invalid active_question value must be rejected (422)
    r_bad_q = client_no_scheduler.post(
        "/api/voice/command",
        json={
            "transcript": "అవును",
            "locale": "te-IN",
            "elder_id": elder1.id,
            "active_question": "ARBITRARY_ADMIN_PROMPT",
        },
    )
    assert r_bad_q.status_code == 422

    # 3. Client cannot inject TAKEN_CONFIRM to bypass IDLE confirmation
    r_inject_q = client_no_scheduler.post(
        "/api/voice/command",
        json={
            "transcript": "అవును",
            "locale": "te-IN",
            "elder_id": elder1.id,
            "active_question": "TAKEN_CONFIRM",
        },
    )
    assert r_inject_q.status_code == 200
    assert r_inject_q.json()["intent"] == "AMBIGUOUS"

    # 4. Disabled schedule must be rejected with 409 SCHEDULE_INVALID
    med1 = db_session.query(Medicine).filter(Medicine.elder_id == elder1.id).first()
    sched1 = db_session.query(Schedule).filter(Schedule.medicine_id == med1.id).first()
    log1 = db_session.query(MedicineLog).filter(MedicineLog.elder_id == elder1.id, MedicineLog.medicine_id == med1.id).first()
    if log1 is None:
        log1 = MedicineLog(
            elder_id=elder1.id,
            medicine_id=med1.id,
            schedule_id=sched1.id,
            status=MedicineStatus.PENDING,
            scheduled_for=utcnow(),
        )
        db_session.add(log1)
    else:
        log1.status = MedicineStatus.PENDING
    sched1.enabled = False
    db_session.commit()

    r_disabled = client_no_scheduler.post(
        "/api/voice/command",
        json={
            "transcript": "తీసుకున్నాను",
            "locale": "te-IN",
            "elder_id": elder1.id,
            "active_medicine_log_id": log1.id,
            "active_question": "MEDICINE_PROMPT",
        },
    )
    assert r_disabled.status_code == 409
    assert r_disabled.json()["code"] == "SCHEDULE_INVALID"

    # Re-enable schedule and test replay protection + duplicate prevention
    sched1.enabled = True
    db_session.commit()

    req_id = "phase5c-replay-uuid-1234"
    r_first = client_no_scheduler.post(
        "/api/voice/command",
        json={
            "transcript": "తీసుకున్నాను",
            "locale": "te-IN",
            "elder_id": elder1.id,
            "active_medicine_log_id": log1.id,
            "active_question": "MEDICINE_PROMPT",
            "client_request_id": req_id,
        },
    )
    assert r_first.status_code == 200
    assert r_first.json()["intent"] == "TAKEN"

    # Replay with same client_request_id succeeds idempotently
    r_replay = client_no_scheduler.post(
        "/api/voice/command",
        json={
            "transcript": "తీసుకున్నాను",
            "locale": "te-IN",
            "elder_id": elder1.id,
            "active_medicine_log_id": log1.id,
            "active_question": "MEDICINE_PROMPT",
            "client_request_id": req_id,
        },
    )
    assert r_replay.status_code == 200
    assert r_replay.json() == r_first.json()

    # Duplicate response with a NEW request_id on already-TAKEN log is rejected (409 PROMPT_CLOSED)
    r_dup = client_no_scheduler.post(
        "/api/voice/command",
        json={
            "transcript": "తీసుకున్నాను",
            "locale": "te-IN",
            "elder_id": elder1.id,
            "active_medicine_log_id": log1.id,
            "active_question": "MEDICINE_PROMPT",
            "client_request_id": "phase5c-new-uuid-5678",
        },
    )
    assert r_dup.status_code == 409
    assert r_dup.json()["code"] == "PROMPT_CLOSED"
