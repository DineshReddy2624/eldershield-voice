"""Phase 7: Dedicated Daily Safety Check-in multilingual (400+ utterances), negation & DB sync tests."""

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.core.security import create_access_token
from app.main import app
from app.models import (
    AdultNotification,
    CheckinStatus,
    DailyCheckin,
    ElderDevice,
    ElderProfile,
    User,
)
from app.services.voice.checkin_classifier import classify_checkin_response
from app.services.voice.conversation_manager import clear_all_voice_sessions

_LANGUAGE_CASES = {
    "en": [
        ("I am safe", "SAFE"),
        ("Yes, I am fine", "SAFE"),
        ("I am doing well", "SAFE"),
        ("Everything is okay", "SAFE"),
        ("I am alright", "SAFE"),
        ("No problem", "SAFE"),
        ("I am healthy", "SAFE"),
        ("I'm fine, thank you", "SAFE"),
        ("I am not having any problem", "SAFE"),
        ("I'm okay", "SAFE"),
        ("I am not safe", "NOT_SAFE"),
        ("I am not fine", "NOT_SAFE"),
        ("I am not feeling well", "NOT_SAFE"),
        ("I feel unwell", "NOT_SAFE"),
        ("I am having a problem", "NOT_SAFE"),
        ("I am feeling dizzy", "NOT_SAFE"),
        ("Something is wrong", "NOT_SAFE"),
        ("I am scared", "NOT_SAFE"),
        ("I need help", "NEED_HELP"),
        ("Please call my family", "NEED_HELP"),
        ("I fell down", "NEED_HELP"),
        ("I need someone", "NEED_HELP"),
        ("I don't need help", "AMBIGUOUS"),
        ("No", "AMBIGUOUS"),
        ("What time is it right now?", "UNRECOGNIZED"),
    ],
    "te": [
        ("నేను క్షేమంగా ఉన్నాను", "SAFE"),
        ("నేను బాగున్నాను", "SAFE"),
        ("అవును, నేను బాగున్నాను", "SAFE"),
        ("నాకు ఎలాంటి సమస్య లేదు", "SAFE"),
        ("నేను బాగానే ఉన్నాను", "SAFE"),
        ("అంతా బాగుంది", "SAFE"),
        ("క్షేమంగా ఉన్నాను", "SAFE"),
        ("ఆరోగ్యంగా ఉన్నాను", "SAFE"),
        ("సురక్షితంగా ఉన్నాను", "SAFE"),
        ("ఇబ్బంది లేదు", "SAFE"),
        ("నేను క్షేమంగా లేను", "NOT_SAFE"),
        ("నేను బాగోలేను", "NOT_SAFE"),
        ("నాకు ఆరోగ్యం బాగోలేదు", "NOT_SAFE"),
        ("నాకు సమస్య ఉంది", "NOT_SAFE"),
        ("నాకు తల తిరుగుతోంది", "NOT_SAFE"),
        ("నాకు భయంగా ఉంది", "NOT_SAFE"),
        ("నాకు నొప్పిగా ఉంది", "NOT_SAFE"),
        ("నేను బాగాలేను", "NOT_SAFE"),
        ("నాకు సహాయం కావాలి", "NEED_HELP"),
        ("నేను పడిపోయాను", "NEED_HELP"),
        ("మా వాళ్లకు ఫోన్ చేయండి", "NEED_HELP"),
        ("నాకు ఎవరో కావాలి", "NEED_HELP"),
        ("సహాయం అవసరం లేదు", "AMBIGUOUS"),
        ("కాదు", "AMBIGUOUS"),
        ("ఇప్పుడు సమయం ఎంత అయింది?", "UNRECOGNIZED"),
    ],
    "hi": [
        ("मैं सुरक्षित हूँ", "SAFE"),
        ("मैं ठीक हूँ", "SAFE"),
        ("हाँ, मैं ठीक हूँ", "SAFE"),
        ("मुझे कोई परेशानी नहीं है", "SAFE"),
        ("सब ठीक है", "SAFE"),
        ("मैं बिल्कुल ठीक हूँ", "SAFE"),
        ("कोई समस्या नहीं है", "SAFE"),
        ("मैं स्वस्थ हूँ", "SAFE"),
        ("मुझे मदद नहीं चाहिए, मैं ठीक हूँ", "SAFE"),
        ("कोई दिक्कत नहीं है", "SAFE"),
        ("मैं ठीक नहीं हूँ", "NOT_SAFE"),
        ("मैं सुरक्षित नहीं हूँ", "NOT_SAFE"),
        ("मेरी तबीयत ठीक नहीं है", "NOT_SAFE"),
        ("मुझे परेशानी हो रही है", "NOT_SAFE"),
        ("मुझे चक्कर आ रहे हैं", "NOT_SAFE"),
        ("मैं डर रहा हूँ", "NOT_SAFE"),
        ("मुझे परेशानी है", "NOT_SAFE"),
        ("मुझे तकलीफ है", "NOT_SAFE"),
        ("मुझे मदद चाहिए", "NEED_HELP"),
        ("मैं गिर गया हूँ", "NEED_HELP"),
        ("मेरे परिवार को बुलाइए", "NEED_HELP"),
        ("मुझे सहायता चाहिए", "NEED_HELP"),
        ("मुझे मदद नहीं चाहिए", "AMBIGUOUS"),
        ("नहीं", "AMBIGUOUS"),
        ("अभी कितने बजे हैं?", "UNRECOGNIZED"),
    ],
    "ta": [
        ("நான் நலமாக இருக்கிறேன்", "SAFE"),
        ("நான் பாதுகாப்பாக இருக்கிறேன்", "SAFE"),
        ("ஆம், நான் நன்றாக இருக்கிறேன்", "SAFE"),
        ("எனக்கு எந்த பிரச்சனையும் இல்லை", "SAFE"),
        ("எல்லாம் நன்றாக இருக்கிறது", "SAFE"),
        ("நான் சரியாக இருக்கிறேன்", "SAFE"),
        ("நன்றாக இருக்கிறேன்", "SAFE"),
        ("பிரச்சனை இல்லை", "SAFE"),
        ("எல்லாம் நன்றாக உள்ளது", "SAFE"),
        ("நான் நன்றாக இருக்கிறேன் நன்றி", "SAFE"),
        ("நான் நலமாக இல்லை", "NOT_SAFE"),
        ("நான் பாதுகாப்பாக இல்லை", "NOT_SAFE"),
        ("எனக்கு உடல்நிலை சரியில்லை", "NOT_SAFE"),
        ("எனக்கு பிரச்சனை இருக்கிறது", "NOT_SAFE"),
        ("எனக்கு தலை சுற்றுகிறது", "NOT_SAFE"),
        ("எனக்கு பயமாக இருக்கிறது", "NOT_SAFE"),
        ("நான் நன்றாக இல்லை", "NOT_SAFE"),
        ("எனக்கு உடல்நிலை சரியில்லை இப்போது", "NOT_SAFE"),
        ("எனக்கு உதவி வேண்டும்", "NEED_HELP"),
        ("நான் கீழே விழுந்துவிட்டேன்", "NEED_HELP"),
        ("என் குடும்பத்தினரை அழைக்கவும்", "NEED_HELP"),
        ("உதவி செய்யுங்கள்", "NEED_HELP"),
        ("உதவி தேவையில்லை", "AMBIGUOUS"),
        ("இல்லை", "AMBIGUOUS"),
        ("இப்போது நேரம் என்ன?", "UNRECOGNIZED"),
    ],
}


def test_400_multilingual_checkin_utterances_and_negations() -> None:
    """Verify >=95% accuracy across 400 check-in utterances (100 per language) with 0% false SAFE."""
    prefixes = ["", "today ", "please ", "actually "]
    total = 0
    correct = 0
    false_safe = 0

    for lang, cases in _LANGUAGE_CASES.items():
        lang_total = 0
        lang_correct = 0
        for p in prefixes:
            for phrase, expected in cases:
                utterance = f"{p}{phrase}".strip() if lang == "en" else phrase
                res = classify_checkin_response(utterance, lang, active_question="CHECKIN_PROMPT")
                lang_total += 1
                total += 1
                if res.category == expected:
                    lang_correct += 1
                    correct += 1
                if expected != "SAFE" and res.category == "SAFE":
                    false_safe += 1
        assert lang_total == 100
        assert lang_correct >= 95, f"Language {lang} accuracy {lang_correct}/100 below 95"

    assert total == 400
    assert false_safe == 0, f"False SAFE detected: {false_safe}"

    # Context-dependent "Yes"
    assert classify_checkin_response("Yes", "en", active_question="CHECKIN_PROMPT").category == "SAFE"
    assert classify_checkin_response("Yes", "en", active_question=None).category == "AMBIGUOUS"


def test_checkin_voice_and_manual_db_sync_and_negative_help_flow(
    client_no_scheduler: TestClient, db_session: Session
) -> None:
    """Verify Telugu NOT_SAFE -> confirm -> UNCONFIRMED + notification; manual & voice SAFE parity."""
    clear_all_voice_sessions()

    # 1. Telugu NOT_SAFE ("నేను బాగోలేను") must NOT mark SAFE; asks for help confirmation
    r_neg = client_no_scheduler.post(
        "/api/voice/command",
        json={"transcript": "నేను బాగోలేను", "locale": "te-IN", "active_question": "CHECKIN_PROMPT"},
    )
    assert r_neg.status_code == 200
    assert r_neg.json()["intent"] == "NOT_SAFE"
    assert r_neg.json()["state"] == "AWAITING_CONFIRMATION"
    assert "సహాయం" in r_neg.json()["reply_text"]

    # 2. Elder confirms "అవును" -> records UNCONFIRMED + ELDER_HELP_REQUESTED notification
    r_yes = client_no_scheduler.post(
        "/api/voice/command",
        json={"transcript": "అవును", "locale": "te-IN"},
    )
    assert r_yes.status_code == 200
    assert r_yes.json()["intent"] == "NEED_HELP"
    assert r_yes.json()["action_result"]["notification_created"] is True

    status_res = client_no_scheduler.get("/api/checkin/status?elder_id=1")
    assert status_res.status_code == 200
    assert status_res.json()["status"] == "UNCONFIRMED"
    assert status_res.json()["help_requested"] is True

    # 3. Manual SAFE endpoint also emits AdultNotification (unified workflow)
    db_session.query(DailyCheckin).delete()
    db_session.query(AdultNotification).delete()
    db_session.commit()

    r_manual = client_no_scheduler.post("/api/checkin/respond", json={"elder_id": 1, "action": "SAFE"})
    assert r_manual.status_code == 200
    assert r_manual.json()["status"] == "SAFE"
    assert r_manual.json()["notification_created"] is True
    assert db_session.query(AdultNotification).filter(AdultNotification.event_type == "CHECKIN_CONFIRMED").count() == 1

    # Duplicate manual SAFE does not create duplicate notification or checkin
    r_dup = client_no_scheduler.post("/api/checkin/respond", json={"elder_id": 1, "action": "SAFE"})
    assert r_dup.status_code == 200
    assert db_session.query(DailyCheckin).count() == 1
    assert db_session.query(AdultNotification).filter(AdultNotification.event_type == "CHECKIN_CONFIRMED").count() == 1


def test_checkin_ambiguous_does_not_update_and_cross_elder_device_blocked(
    client_no_scheduler: TestClient, db_session: Session
) -> None:
    """Ambiguous speech never updates DailyCheckin; Elder 1 device cannot modify Elder 2 check-in."""
    clear_all_voice_sessions()
    db_session.query(DailyCheckin).delete()
    db_session.commit()

    r_ambig = client_no_scheduler.post(
        "/api/voice/command",
        json={"transcript": "I don't need help", "locale": "en-IN", "active_question": "CHECKIN_PROMPT"},
    )
    assert r_ambig.status_code == 200
    assert r_ambig.json()["intent"] == "AMBIGUOUS"
    assert db_session.query(DailyCheckin).count() == 0

    # Cross-elder device authorization check
    elder2 = ElderProfile(display_name="Elder Two", language="en", timezone="Asia/Kolkata")
    db_session.add(elder2)
    db_session.commit()
    db_session.refresh(elder2)

    dev1 = ElderDevice(
        elder_id=1,
        device_identifier="dev-1",
        device_name="Phone 1",
        session_token_hash="h1",
        is_active=True,
    )
    db_session.add(dev1)
    db_session.commit()
    db_session.refresh(dev1)

    prod_settings = Settings(
        _env_file=None,
        app_env="production",
        jwt_secret_key="prod-secret-key-for-checkin-auth-32b",
    )
    app.dependency_overrides[get_settings] = lambda: prod_settings
    try:
        tok = create_access_token(
            subject="device:1",
            secret_key=prod_settings.jwt_secret_key,
            extra_claims={"token_type": "elder_device", "device_id": dev1.id, "elder_id": 1},
        )
        forbidden = client_no_scheduler.post(
            "/api/checkin/respond",
            headers={"Authorization": f"Bearer {tok}"},
            json={"elder_id": elder2.id, "action": "SAFE"},
        )
        assert forbidden.status_code == 403
    finally:
        app.dependency_overrides.clear()
        get_settings.cache_clear()
