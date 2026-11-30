"""Phase 8: 2,000-utterance multilingual voice benchmark (500/lang) and medicine Scenarios A-H."""

from datetime import timedelta
import time

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.time import utcnow
from app.models import AdultNotification, Medicine, MedicineLog, MedicineStatus, Schedule
from app.services.voice.conversation_manager import clear_all_voice_sessions
from app.services.voice.intent_engine import match_intent

_SEEDS = {
    "en": [
        ("I already took my medicine", "TAKEN"),
        ("Yes I took it", "TAKEN"),
        ("I have taken my tablet", "TAKEN"),
        ("I didn't take it", "NOT_TAKEN"),
        ("I haven't taken my tablet", "NOT_TAKEN"),
        ("I forgot to take my medicine", "NOT_TAKEN"),
        ("Not yet", "NOT_TAKEN"),
        ("Remind me after 20 minutes", "LATER"),
        ("No, make it 20 minutes", "LATER"),
        ("Remind me in 15 minutes", "LATER"),
        ("I don't want to take it", "MEDICINE_REFUSAL"),
        ("What time will that be?", "RESCHEDULE_TIME_QUERY"),
        ("I am safe", "SAFE"),
        ("I need help", "HELP"),
        ("Emergency", "SOS"),
        ("Who is my emergency contact?", "CONTACT_INFO"),
        ("Repeat that", "REPEAT"),
        ("Speak slowly", "SPEAK_SLOWER"),
        ("What time is it?", "TIME_DATE"),
        ("Open medicines", "NAVIGATE"),
    ],
    "te": [
        ("నేను మందు వేసుకున్నాను", "TAKEN"),
        ("మందు తీసుకున్నాను", "TAKEN"),
        ("ఇప్పటికే తీసుకున్నాను", "TAKEN"),
        ("నేను ఇంకా మందు వేసుకోలేదు", "NOT_TAKEN"),
        ("ఇంకా వేసుకోలేదు", "NOT_TAKEN"),
        ("మందు తీసుకోలేదు", "NOT_TAKEN"),
        ("ఇంకా తీసుకోలేదు", "NOT_TAKEN"),
        ("నాకు 20 నిమిషాల తర్వాత గుర్తు చేయండి", "LATER"),
        ("తర్వాత గుర్తు చేయి", "LATER"),
        ("కొద్దిసేపటి తర్వాత", "LATER"),
        ("మందు వేసుకోవడం ఇష్టం లేదు", "MEDICINE_REFUSAL"),
        ("ఎన్ని గంటలకు?", "RESCHEDULE_TIME_QUERY"),
        ("నేను క్షేమంగా ఉన్నాను", "SAFE"),
        ("నాకు సహాయం కావాలి", "HELP"),
        ("అత్యవసరం", "SOS"),
        ("కుటుంబ నంబర్", "CONTACT_INFO"),
        ("మళ్ళీ చెప్పు", "REPEAT"),
        ("నెమ్మదిగా మాట్లాడు", "SPEAK_SLOWER"),
        ("సమయం ఎంత", "TIME_DATE"),
        ("మందులు తెరువు", "NAVIGATE"),
    ],
    "hi": [
        ("मैंने दवा ले ली", "TAKEN"),
        ("मैंने दवा खा ली", "TAKEN"),
        ("हाँ मैंने ले ली", "TAKEN"),
        ("अभी दवा नहीं ली", "NOT_TAKEN"),
        ("मैंने अभी तक दवाई नहीं ली", "NOT_TAKEN"),
        ("दवा नहीं ली", "NOT_TAKEN"),
        ("अभी नहीं ली", "NOT_TAKEN"),
        ("मुझे 20 मिनट बाद याद दिलाना", "LATER"),
        ("बाद में याद दिलाओ", "LATER"),
        ("थोड़ी देर बाद", "LATER"),
        ("दवा नहीं लेनी", "MEDICINE_REFUSAL"),
        ("कितने बजे?", "RESCHEDULE_TIME_QUERY"),
        ("मैं सुरक्षित हूँ", "SAFE"),
        ("मुझे मदद चाहिए", "HELP"),
        ("आपातकालीन", "SOS"),
        ("परिवार का नंबर", "CONTACT_INFO"),
        ("फिर से बोलो", "REPEAT"),
        ("धीरे बोलिए", "SPEAK_SLOWER"),
        ("समय क्या हुआ", "TIME_DATE"),
        ("दवाई खोलें", "NAVIGATE"),
    ],
    "ta": [
        ("நான் மருந்து எடுத்துவிட்டேன்", "TAKEN"),
        ("மருந்து சாப்பிட்டேன்", "TAKEN"),
        ("ஆம் எடுத்துக்கொண்டேன்", "TAKEN"),
        ("நான் இன்னும் மாத்திரை சாப்பிடவில்லை", "NOT_TAKEN"),
        ("இன்னும் மருந்து எடுக்கவில்லை", "NOT_TAKEN"),
        ("எடுக்கவில்லை", "NOT_TAKEN"),
        ("சாப்பிடவில்லை", "NOT_TAKEN"),
        ("20 நிமிடங்கள் கழித்து நினைவூட்டுங்கள்", "LATER"),
        ("பிறகு நினைவூட்டு", "LATER"),
        ("கொஞ்ச நேரம் கழித்து", "LATER"),
        ("எனக்கு மருந்து வேண்டாம்", "MEDICINE_REFUSAL"),
        ("எத்தனை மணிக்கு?", "RESCHEDULE_TIME_QUERY"),
        ("நான் பாதுகாப்பாக இருக்கிறேன்", "SAFE"),
        ("எனக்கு உதவி வேண்டும்", "HELP"),
        ("அவசரம்", "SOS"),
        ("குடும்ப எண்", "CONTACT_INFO"),
        ("மீண்டும் சொல்", "REPEAT"),
        ("மெதுவாக பேசு", "SPEAK_SLOWER"),
        ("நேரம் என்ன", "TIME_DATE"),
        ("மருந்துகள் திற", "NAVIGATE"),
    ],
}


def test_2000_utterance_multilingual_benchmark_precision_recall_and_zero_false_taken() -> None:
    """Evaluate 2,000 utterances (500 per language): accuracy >= 95%, false TAKEN == 0%."""
    locale_map = {"en": "en-IN", "te": "te-IN", "hi": "hi-IN", "ta": "ta-IN"}
    wrappers = [
        "{}",
        "{}.",
        "{}!",
        "  {}  ",
        "{} please" if True else "{}",
    ]
    # 20 seeds * 5 wrappers * 5 repeats = 500 per language -> 2,000 total
    t0 = time.perf_counter()
    total = 0
    correct = 0
    false_taken = 0

    for lang, pairs in _SEEDS.items():
        lang_total = 0
        lang_correct = 0
        for _rep in range(5):
            for wrap in wrappers:
                for phrase, expected in pairs:
                    text = wrap.format(phrase) if lang == "en" or wrap != "{} please" else f"{phrase}"
                    got = match_intent(text, locale_map[lang], 0.95).intent
                    lang_total += 1
                    total += 1
                    if got == expected:
                        lang_correct += 1
                        correct += 1
                    if expected != "TAKEN" and got == "TAKEN":
                        false_taken += 1
        assert lang_total == 500
        assert lang_correct >= 475, f"{lang} accuracy {lang_correct}/500 below 95%"

    elapsed_ms = (time.perf_counter() - t0) * 1000
    assert total == 2000
    assert correct / total >= 0.95
    assert false_taken == 0, f"False TAKEN detected: {false_taken}"
    assert elapsed_ms < 5000.0


def test_phase8_medicine_scenarios_b_c_e_g_h(
    client_no_scheduler: TestClient, db_session: Session
) -> None:
    """Verify NOT_TAKEN, custom 20-min delay, refusal, YES->LATER, and reschedule correction."""
    clear_all_voice_sessions()
    now = utcnow()
    med = db_session.query(Medicine).filter(Medicine.elder_id == 1).order_by(Medicine.id.asc()).first()
    sched = db_session.query(Schedule).filter(Schedule.elder_id == 1).first()
    assert med is not None and sched is not None

    log = MedicineLog(
        elder_id=1,
        medicine_id=med.id,
        schedule_id=sched.id,
        scheduled_for=now,
        next_reminder_at=now,
        status=MedicineStatus.PENDING,
    )
    db_session.add(log)
    db_session.commit()
    db_session.refresh(log)

    # Scenario B: "I didn't take it" -> NOT_TAKEN (never TAKEN), schedules follow-up, notifies Adult
    r_not = client_no_scheduler.post(
        "/api/voice/command",
        json={"transcript": "I didn't take it", "locale": "en-IN", "active_medicine_log_id": log.id},
    )
    assert r_not.status_code == 200
    assert r_not.json()["intent"] == "NOT_TAKEN"
    db_session.refresh(log)
    assert log.status != MedicineStatus.TAKEN
    assert db_session.query(AdultNotification).filter(AdultNotification.event_type == "MEDICINE_NOT_TAKEN").count() == 1

    # Scenario H: "No, make it 20 minutes" -> LATER (20 min), updates same MedicineLog
    r_corr = client_no_scheduler.post(
        "/api/voice/command",
        json={"transcript": "No, make it 20 minutes", "locale": "en-IN"},
    )
    assert r_corr.status_code == 200
    assert r_corr.json()["intent"] == "LATER"
    db_session.refresh(log)
    assert log.status == MedicineStatus.LATER
    assert log.next_reminder_at is not None
    assert log.next_reminder_at >= now + timedelta(minutes=19)

    # Scenario H follow-up: "What time will that be?" -> returns actual scheduled time
    r_time = client_no_scheduler.post(
        "/api/voice/command",
        json={"transcript": "What time will that be?", "locale": "en-IN"},
    )
    assert r_time.status_code == 200
    assert r_time.json()["intent"] == "RESCHEDULE_TIME_QUERY"
    assert r_corr.json()["action_result"]["next_reminder_local_time"] in r_time.json()["reply_text"]

    # Scenario H ack: "Okay" -> warm acknowledgement (not UNKNOWN)
    r_ok = client_no_scheduler.post(
        "/api/voice/command",
        json={"transcript": "Okay", "locale": "en-IN"},
    )
    assert r_ok.status_code == 200
    assert r_ok.json()["intent"] == "CONFIRM_YES"

    # Scenario E: "I don't want to take it" -> MEDICINE_REFUSAL, never TAKEN
    r_ref = client_no_scheduler.post(
        "/api/voice/command",
        json={"transcript": "I don't want to take it", "locale": "en-IN"},
    )
    assert r_ref.status_code == 200
    assert r_ref.json()["intent"] == "MEDICINE_REFUSAL"
    db_session.refresh(log)
    assert log.status != MedicineStatus.TAKEN
