"""Phase 4E tests: 200-phrase multilingual dataset (50 per language), NOT_TAKEN/AMBIGUOUS safety, and IST midnight boundaries."""

from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.config import Settings
from app.core.time import get_elder_today_window_utc
from app.models import ElderProfile, Medicine, MedicineLog, MedicineStatus, Schedule
from app.services import medicine_service
from app.services.voice.conversation_manager import clear_all_voice_sessions
from app.services.voice.intent_engine import match_intent

# 50 phrases per language (200 total) across 10 categories
DATASET = {
    "en": [
        # TAKEN (5)
        ("I have taken it", "TAKEN"),
        ("I already took my medicine", "TAKEN"),
        ("Medicine taken", "TAKEN"),
        ("Took medicine", "TAKEN"),
        ("Yes I have taken the tablet", "TAKEN"),
        # NOT_TAKEN (5)
        ("Not yet", "NOT_TAKEN"),
        ("I haven't taken it", "NOT_TAKEN"),
        ("Have not taken", "NOT_TAKEN"),
        ("Did not take it", "NOT_TAKEN"),
        ("I didn't take my medicine", "NOT_TAKEN"),
        # LATER (5)
        ("Remind me later", "LATER"),
        ("Later please", "LATER"),
        ("Remind me in 15 minutes", "LATER"),
        ("Snooze reminder", "LATER"),
        ("After some time", "LATER"),
        # HELP (5)
        ("I need help", "HELP"),
        ("Help me please", "HELP"),
        ("I am not feeling well", "HELP"),
        ("I need assistance", "HELP"),
        ("Feeling unwell today", "HELP"),
        # SOS (5)
        ("Emergency", "SOS"),
        ("SOS", "SOS"),
        ("I have fallen", "SOS"),
        ("Call my family", "SOS"),
        ("Tell my family I need help", "SOS"),
        # CLARIFICATION / MEDICINE_STATUS (5)
        ("Which medicine?", "MEDICINE_STATUS"),
        ("What medicines do I have?", "MEDICINE_STATUS"),
        ("When is my next medicine?", "MEDICINE_STATUS"),
        ("Am I supposed to take any medicine now?", "MEDICINE_STATUS"),
        ("Which one?", "MEDICINE_STATUS"),
        # CONTACT_LOOKUP (5)
        ("Who is my emergency contact?", "CONTACT_INFO"),
        ("Family contact number", "CONTACT_INFO"),
        ("Who should I call?", "CONTACT_INFO"),
        ("Show family phone", "CONTACT_INFO"),
        ("Emergency contact", "CONTACT_INFO"),
        # SAFETY_CONFIRMATION (5)
        ("I am fine", "SAFE"),
        ("I am safe", "SAFE"),
        ("I am okay", "SAFE"),
        ("I am good today", "SAFE"),
        ("Feeling fine", "SAFE"),
        # UNKNOWN (5)
        ("The weather looks cloudy", "UNKNOWN"),
        ("Turn on the kitchen light", "UNKNOWN"),
        ("Play some classical music", "UNKNOWN"),
        ("What is the cricket score", "UNKNOWN"),
        ("Random unrelated sentence", "UNKNOWN"),
        # AMBIGUOUS / CONTRADICTORY (5)
        ("Yes I took it, no I didn't", "AMBIGUOUS"),
        ("I have taken it, actually not yet", "AMBIGUOUS"),
        ("Taken, no I haven't taken", "AMBIGUOUS"),
        ("Yes and no", "AMBIGUOUS"),
        ("I took my medicine, did not take it", "AMBIGUOUS"),
    ],
    "te": [
        # TAKEN (5)
        ("తీసుకున్నాను", "TAKEN"),
        ("అవును, తీసుకున్నాను", "TAKEN"),
        ("నేను మందులు వేసుకున్నాను", "TAKEN"),
        ("మందు వేసుకున్నాను", "TAKEN"),
        ("వేసుకున్నాను", "TAKEN"),
        # NOT_TAKEN (5)
        ("ఇంకా తీసుకోలేదు", "NOT_TAKEN"),
        ("తీసుకోలేదు", "NOT_TAKEN"),
        ("మందు ఇంకా తీసుకోలేదు", "NOT_TAKEN"),
        ("వేసుకోలేదు", "NOT_TAKEN"),
        ("నేను ఇంకా వేసుకోలేదు", "NOT_TAKEN"),
        # LATER (5)
        ("తర్వాత గుర్తు చేయి", "LATER"),
        ("తర్వాత తీసుకుంటాను", "LATER"),
        ("తర్వాత", "LATER"),
        ("కాసేపు ఆగి గుర్తు చేయి", "LATER"),
        ("ఇప్పుడు కాదు తర్వాత", "LATER"),
        # HELP (5)
        ("నాకు సహాయం కావాలి", "HELP"),
        ("సహాయం", "HELP"),
        ("బాగోలేదు", "HELP"),
        ("నాకు బాగోలేదు", "HELP"),
        ("దయచేసి సహాయం చేయండి", "HELP"),
        # SOS (5)
        ("అత్యవసరం", "SOS"),
        ("ఎమర్జెన్సీ", "SOS"),
        ("నా కుటుంబానికి కాల్ చేయి", "SOS"),
        ("పడిపోయాను", "SOS"),
        ("ప్రమాదంలో ఉన్నాను", "SOS"),
        # CLARIFICATION / MEDICINE_STATUS (5)
        ("ఏ మందు?", "MEDICINE_STATUS"),
        ("ఈరోజు నా మందులు ఏమిటి?", "MEDICINE_STATUS"),
        ("నాకు మందులు గుర్తు చేయి", "MEDICINE_STATUS"),
        ("మందుల సమయం ఎప్పుడు?", "MEDICINE_STATUS"),
        ("ఏ మందు వేసుకోవాలి?", "MEDICINE_STATUS"),
        # CONTACT_LOOKUP (5)
        ("కుటుంబ సంప్రదింపు నంబర్", "CONTACT_INFO"),
        ("అత్యవసర నంబర్ ఏమిటి", "CONTACT_INFO"),
        ("కుటుంబానికి ఫోన్", "CONTACT_INFO"),
        ("సంప్రదింపు నంబర్ చెప్పు", "CONTACT_INFO"),
        ("అత్యవసర నంబర్", "CONTACT_INFO"),
        # SAFETY_CONFIRMATION (5)
        ("నేను బాగున్నాను", "SAFE"),
        ("నేను క్షేమంగా ఉన్నాను", "SAFE"),
        ("బాగున్నాను", "SAFE"),
        ("ఈరోజు నేను బాగున్నాను", "SAFE"),
        ("అంతా క్షేమంగా ఉన్నాను", "SAFE"),
        # UNKNOWN (5)
        ("బయట వర్షం పడుతోంది", "UNKNOWN"),
        ("టీవీ ఆన్ చేయి", "UNKNOWN"),
        ("సమయం ఎంత అయింది? కాదు పాట పెట్టు", "UNKNOWN"),
        ("వంట గదిలో లైట్ వేయి", "UNKNOWN"),
        ("సంబంధం లేని మాటలు", "UNKNOWN"),
        # AMBIGUOUS / CONTRADICTORY (5)
        ("తీసుకున్నాను కానీ ఇంకా తీసుకోలేదు", "AMBIGUOUS"),
        ("అవును వేసుకున్నాను లేదు తీసుకోలేదు", "AMBIGUOUS"),
        ("వేసుకున్నాను కాదు వేసుకోలేదు", "AMBIGUOUS"),
        ("అవును కాదు", "AMBIGUOUS"),
        ("తీసుకున్నాను, తీసుకోలేదు", "AMBIGUOUS"),
    ],
    "hi": [
        # TAKEN (5)
        ("मैंने दवा ले ली", "TAKEN"),
        ("दवा ले ली", "TAKEN"),
        ("हाँ मैंने दवा ले ली है", "TAKEN"),
        ("दवाई खा ली", "TAKEN"),
        ("मैंने अपनी दवा खा ली", "TAKEN"),
        # NOT_TAKEN (5)
        ("अभी नहीं ली", "NOT_TAKEN"),
        ("नहीं ली", "NOT_TAKEN"),
        ("दवा नहीं ली", "NOT_TAKEN"),
        ("अभी नहीं खाई", "NOT_TAKEN"),
        ("मैंने दवा नहीं ली है", "NOT_TAKEN"),
        # LATER (5)
        ("बाद में याद दिलाओ", "LATER"),
        ("बाद में", "LATER"),
        ("थोड़ी देर बाद याद दिलाओ", "LATER"),
        ("थोड़ी देर बाद", "LATER"),
        ("अभी नहीं बाद में याद दिलाओ", "LATER"),
        # HELP (5)
        ("मुझे मदद चाहिए", "HELP"),
        ("मदद", "HELP"),
        ("तबीयत ठीक नहीं", "HELP"),
        ("मैं ठीक नहीं हूँ", "HELP"),
        ("कृपया मदद करें", "HELP"),
        # SOS (5)
        ("आपातकाल", "SOS"),
        ("मैं गिर गया", "SOS"),
        ("मैं गिर गई", "SOS"),
        ("परिवार को कॉल करो", "SOS"),
        ("बचाओ", "SOS"),
        # CLARIFICATION / MEDICINE_STATUS (5)
        ("कौन सी दवा?", "MEDICINE_STATUS"),
        ("आज मेरी दवाइयाँ कौन सी हैं?", "MEDICINE_STATUS"),
        ("मुझे दवा याद दिलाओ", "MEDICINE_STATUS"),
        ("दवा का समय क्या है?", "MEDICINE_STATUS"),
        ("कौन सी दवा लेनी है?", "MEDICINE_STATUS"),
        # CONTACT_LOOKUP (5)
        ("परिवार का नंबर", "CONTACT_INFO"),
        ("आपातकालीन संपर्क", "CONTACT_INFO"),
        ("परिवार का नंबर बताओ", "CONTACT_INFO"),
        ("आपातकालीन नंबर क्या है", "CONTACT_INFO"),
        ("परिवार को फोन नंबर", "CONTACT_INFO"),
        # SAFETY_CONFIRMATION (5)
        ("मैं ठीक हूँ", "SAFE"),
        ("मैं सुरक्षित हूँ", "SAFE"),
        ("ठीक हूँ", "SAFE"),
        ("आज मैं ठीक हूँ", "SAFE"),
        ("सब ठीक है मैं सुरक्षित हूँ", "SAFE"),
        # UNKNOWN (5)
        ("बाहर धूप निकली है", "UNKNOWN"),
        ("टीवी चालू करो", "UNKNOWN"),
        ("गाना बजाओ", "UNKNOWN"),
        ("रसोई की बत्ती जलाओ", "UNKNOWN"),
        ("असंगत वाक्य यहाँ है", "UNKNOWN"),
        # AMBIGUOUS / CONTRADICTORY (5)
        ("दवा ले ली पर अभी नहीं ली", "AMBIGUOUS"),
        ("हाँ ले ली नहीं नहीं ली", "AMBIGUOUS"),
        ("खा ली लेकिन अभी नहीं खाई", "AMBIGUOUS"),
        ("हाँ और नहीं", "AMBIGUOUS"),
        ("दवा ले ली, दवा नहीं ली", "AMBIGUOUS"),
    ],
    "ta": [
        # TAKEN (5)
        ("நான் மருந்து எடுத்துவிட்டேன்", "TAKEN"),
        ("மருந்து சாப்பிட்டேன்", "TAKEN"),
        ("எடுத்துவிட்டேன்", "TAKEN"),
        ("ஆம் நான் மருந்து எடுத்துவிட்டேன்", "TAKEN"),
        ("மருந்து எடுத்துவிட்டேன்", "TAKEN"),
        # NOT_TAKEN (5)
        ("இன்னும் எடுக்கவில்லை", "NOT_TAKEN"),
        ("எடுக்கவில்லை", "NOT_TAKEN"),
        ("சாப்பிடவில்லை", "NOT_TAKEN"),
        ("மருந்து இன்னும் எடுக்கவில்லை", "NOT_TAKEN"),
        ("நான் இன்னும் சாப்பிடவில்லை", "NOT_TAKEN"),
        # LATER (5)
        ("பிறகு நினைவூட்டு", "LATER"),
        ("பிறகு", "LATER"),
        ("கொஞ்ச நேரம் கழித்து", "LATER"),
        ("பிறகு நினைவூட்டுங்கள்", "LATER"),
        ("கொஞ்ச நேரம் கழித்து நினைவூட்டு", "LATER"),
        # HELP (5)
        ("எனக்கு உதவி வேண்டும்", "HELP"),
        ("உதவி", "HELP"),
        ("உடம்பு சரியில்லை", "HELP"),
        ("எனக்கு உடம்பு சரியில்லை", "HELP"),
        ("தயவுசெய்து உதவி செய்யுங்கள்", "HELP"),
        # SOS (5)
        ("அவசரம்", "SOS"),
        ("நான் விழுந்துவிட்டேன்", "SOS"),
        ("ஆபத்து", "SOS"),
        ("குடும்பத்திற்கு அழை", "SOS"),
        ("காப்பாற்றுங்கள்", "SOS"),
        # CLARIFICATION / MEDICINE_STATUS (5)
        ("எந்த மருந்து?", "MEDICINE_STATUS"),
        ("இன்று என்ன மருந்து?", "MEDICINE_STATUS"),
        ("எனக்கு மருந்தை நினைவூட்டு", "MEDICINE_STATUS"),
        ("எந்த மருந்து எடுக்க வேண்டும்?", "MEDICINE_STATUS"),
        ("இன்று என்ன மருந்து உள்ளது?", "MEDICINE_STATUS"),
        # CONTACT_LOOKUP (5)
        ("குடும்ப எண்", "CONTACT_INFO"),
        ("அவசர தொடர்பு", "CONTACT_INFO"),
        ("குடும்ப எண் சொல்லுங்கள்", "CONTACT_INFO"),
        ("அவசர தொடர்பு எண்", "CONTACT_INFO"),
        ("குடும்பத் தொடர்பு", "CONTACT_INFO"),
        # SAFETY_CONFIRMATION (5)
        ("நான் நலமாக இருக்கிறேன்", "SAFE"),
        ("நான் பாதுகாப்பாக இருக்கிறேன்", "SAFE"),
        ("நலமாக இருக்கிறேன்", "SAFE"),
        ("இன்று நான் நலமாக இருக்கிறேன்", "SAFE"),
        ("பாதுகாப்பாக இருக்கிறேன்", "SAFE"),
        # UNKNOWN (5)
        ("வெளியே மழை பெய்கிறது", "UNKNOWN"),
        ("தொலைக்காட்சி ஆன் செய்", "UNKNOWN"),
        ("பாடல் போடு", "UNKNOWN"),
        ("சமையலறை விளக்கு போடு", "UNKNOWN"),
        ("தொடர்பில்லாத வாக்கியம்", "UNKNOWN"),
        # AMBIGUOUS / CONTRADICTORY (5)
        ("எடுத்துவிட்டேன் ஆனால் இன்னும் எடுக்கவில்லை", "AMBIGUOUS"),
        ("ஆம் எடுத்துவிட்டேன் இல்லை எடுக்கவில்லை", "AMBIGUOUS"),
        ("சாப்பிட்டேன் ஆனால் சாப்பிடவில்லை", "AMBIGUOUS"),
        ("ஆம் இல்லை", "AMBIGUOUS"),
        ("மருந்து சாப்பிட்டேன், எடுக்கவில்லை", "AMBIGUOUS"),
    ],
}


def test_multilingual_200_phrase_dataset_accuracy_and_zero_false_taken() -> None:
    """Verify >=95% intent accuracy and 0% false TAKEN across 200 phrases in te, hi, ta, en."""
    locale_map = {"en": "en-IN", "te": "te-IN", "hi": "hi-IN", "ta": "ta-IN"}
    for lang, pairs in DATASET.items():
        assert len(pairs) == 50, f"Expected 50 phrases for {lang}, got {len(pairs)}"
        correct = 0
        false_taken = 0
        for text, expected in pairs:
            got = match_intent(text, locale_map[lang]).intent
            if got == expected:
                correct += 1
            if expected in ("NOT_TAKEN", "LATER", "UNKNOWN", "AMBIGUOUS") and got == "TAKEN":
                false_taken += 1
        assert false_taken == 0, f"False TAKEN detected for {lang}: {false_taken}"
        assert correct >= 48, f"Accuracy too low for {lang}: {correct}/50"


def test_telugu_not_taken_and_ambiguous_never_mark_taken(
    client_no_scheduler: TestClient, db_session: Session
) -> None:
    """'ఇంకా తీసుకోలేదు' (NOT_TAKEN) and contradictory Telugu never mark medicine TAKEN."""
    clear_all_voice_sessions()
    now = datetime.now(timezone.utc)
    med = db_session.query(Medicine).filter(Medicine.elder_id == 1).first()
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

    not_taken = client_no_scheduler.post(
        "/api/voice/command",
        json={"transcript": "ఇంకా తీసుకోలేదు", "locale": "te-IN"},
    )
    assert not_taken.status_code == 200
    assert not_taken.json()["intent"] == "NOT_TAKEN"
    db_session.refresh(log)
    assert log.status == MedicineStatus.PENDING

    ambig = client_no_scheduler.post(
        "/api/voice/command",
        json={"transcript": "తీసుకున్నాను కానీ ఇంకా తీసుకోలేదు", "locale": "te-IN"},
    )
    assert ambig.status_code == 200
    assert ambig.json()["intent"] == "AMBIGUOUS"
    db_session.refresh(log)
    assert log.status == MedicineStatus.PENDING


def test_ist_midnight_boundary_and_relative_dates(db_session: Session) -> None:
    """Verify Asia/Kolkata midnight boundary (23:55 IST vs 00:05 IST) isolates yesterday/today/tomorrow."""
    ist = ZoneInfo("Asia/Kolkata")
    # 2026-11-30 23:55 IST == 2026-11-30 18:25 UTC
    before_midnight = datetime(2026, 11, 30, 18, 25, 0, tzinfo=timezone.utc)
    # 2026-12-01 00:05 IST == 2026-11-30 18:35 UTC
    after_midnight = datetime(2026, 11, 30, 18, 35, 0, tzinfo=timezone.utc)

    d1, s1, e1 = get_elder_today_window_utc("Asia/Kolkata", now_utc=before_midnight)
    d2, s2, e2 = get_elder_today_window_utc("Asia/Kolkata", now_utc=after_midnight)

    assert d1.isoformat() == "2026-11-30"
    assert d2.isoformat() == "2026-12-01"
    assert e1 == s2
    assert (d2 - d1) == timedelta(days=1)

    elder = db_session.get(ElderProfile, 1)
    assert elder is not None
    # Tick at 08:30 IST today vs tomorrow creates separate daily logs
    today_morning = datetime(2026, 11, 30, 3, 0, 0, tzinfo=timezone.utc)
    tomorrow_morning = datetime(2026, 12, 1, 3, 0, 0, tzinfo=timezone.utc)
    ids_today = medicine_service.tick(db_session, now=today_morning, settings=Settings(_env_file=None))
    ids_tomorrow = medicine_service.tick(db_session, now=tomorrow_morning, settings=Settings(_env_file=None))
    assert len(ids_today) >= 1 and len(ids_tomorrow) >= 1
    assert not set(ids_tomorrow).issubset(set(ids_today))
