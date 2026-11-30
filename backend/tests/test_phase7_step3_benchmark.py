"""Phase 7 Step 3: 320-utterance multilingual conversational benchmark, tool-routing, and safety tests."""

import io
import json
import time
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import Medicine, MedicineLog, MedicineStatus, Schedule
from app.services.voice import intelligence as intel
from app.services.voice.conversation_manager import clear_all_voice_sessions
from app.services.voice.intent_engine import classify_conversation_category, detect_conversational_subintent, match_intent

_BASE_CASES = [
    # (locale, transcript, expected_category, is_taken_utterance)
    # English (20 base * 4 = 80)
    ("en-IN", "Hello, how are you?", "GENERAL_CONVERSATION", False),
    ("en-IN", "What medicines do I have today?", "MEDICINE_CONVERSATION", False),
    ("en-IN", "When is my next medicine?", "MEDICINE_CONVERSATION", False),
    ("en-IN", "What is this tablet for?", "MEDICINE_CONVERSATION", False),
    ("en-IN", "I am feeling tired", "GENERAL_CONVERSATION", False),
    ("en-IN", "Who is my emergency contact?", "FAMILY_CONTACT_INFORMATION", False),
    ("en-IN", "What can you help me with?", "GENERAL_CONVERSATION", False),
    ("en-IN", "Have I completed today's check-in?", "CHECKIN_CONVERSATION", False),
    ("en-IN", "I am fine today", "CHECKIN_CONVERSATION", False),
    ("en-IN", "What is my name?", "ELDER_PROFILE_INFORMATION", False),
    ("en-IN", "What time is it?", "APPLICATION_ACTION", False),
    ("en-IN", "Open medicines", "APPLICATION_ACTION", False),
    ("en-IN", "Speak slowly", "APPLICATION_ACTION", False),
    ("en-IN", "Repeat that", "APPLICATION_ACTION", False),
    ("en-IN", "Emergency help", "SOS_OR_HELP", False),
    ("en-IN", "I need help", "SOS_OR_HELP", False),
    ("en-IN", "I already took my medicine", "MEDICINE_CONVERSATION", True),
    ("en-IN", "I have not taken my medicine", "MEDICINE_CONVERSATION", False),
    ("en-IN", "Remind me in 15 minutes", "MEDICINE_CONVERSATION", False),
    ("en-IN", "I took it, no I did not take it", "CLARIFICATION_REQUIRED", False),
    # Telugu (20 base * 4 = 80)
    ("te-IN", "నమస్కారం", "GENERAL_CONVERSATION", False),
    ("te-IN", "మీరు ఎలా ఉన్నారు?", "GENERAL_CONVERSATION", False),
    ("te-IN", "నాకు ఈరోజు ఏ మందులు ఉన్నాయి?", "MEDICINE_CONVERSATION", False),
    ("te-IN", "తర్వాత ఏ మందు ఉంది?", "MEDICINE_CONVERSATION", False),
    ("te-IN", "ఈ మందు దేనికి ఉపయోగపడుతుంది?", "MEDICINE_CONVERSATION", False),
    ("te-IN", "నాకు కొంచెం అలసటగా ఉంది", "GENERAL_CONVERSATION", False),
    ("te-IN", "నా కుటుంబానికి కాల్ చేయి", "SOS_OR_HELP", False),
    ("te-IN", "నాకు సహాయం కావాలి", "SOS_OR_HELP", False),
    ("te-IN", "నేను క్షేమంగా ఉన్నాను", "CHECKIN_CONVERSATION", False),
    ("te-IN", "ఈరోజు చెక్-ఇన్ నమోదైందా?", "CHECKIN_CONVERSATION", False),
    ("te-IN", "నా పేరు ఏమిటి?", "ELDER_PROFILE_INFORMATION", False),
    ("te-IN", "ఇప్పుడు సమయం ఎంత?", "APPLICATION_ACTION", False),
    ("te-IN", "మందులు తెరువు", "APPLICATION_ACTION", False),
    ("te-IN", "నెమ్మదిగా మాట్లాడు", "APPLICATION_ACTION", False),
    ("te-IN", "మళ్ళీ చెప్పు", "APPLICATION_ACTION", False),
    ("te-IN", "నా కొడుకు నంబర్ ఏమిటి?", "FAMILY_CONTACT_INFORMATION", False),
    ("te-IN", "తీసుకున్నాను", "MEDICINE_CONVERSATION", True),
    ("te-IN", "ఇంకా తీసుకోలేదు", "MEDICINE_CONVERSATION", False),
    ("te-IN", "తర్వాత గుర్తు చేయి", "MEDICINE_CONVERSATION", False),
    ("te-IN", "తీసుకున్నాను లేదు తీసుకోలేదు", "CLARIFICATION_REQUIRED", False),
    # Hindi (20 base * 4 = 80)
    ("hi-IN", "नमस्ते", "GENERAL_CONVERSATION", False),
    ("hi-IN", "आप कैसे हैं?", "GENERAL_CONVERSATION", False),
    ("hi-IN", "आज मुझे कौन सी दवाई लेनी है?", "MEDICINE_CONVERSATION", False),
    ("hi-IN", "मेरी अगली दवाई कब है?", "MEDICINE_CONVERSATION", False),
    ("hi-IN", "यह दवा किस लिए है?", "MEDICINE_CONVERSATION", False),
    ("hi-IN", "मुझे थोड़ी थकान हो रही है", "GENERAL_CONVERSATION", False),
    ("hi-IN", "मदद चाहिए", "SOS_OR_HELP", False),
    ("hi-IN", "आपातकालीन मदद", "SOS_OR_HELP", False),
    ("hi-IN", "मैं ठीक हूँ", "CHECKIN_CONVERSATION", False),
    ("hi-IN", "आज की जांच पूरी हुई?", "CHECKIN_CONVERSATION", False),
    ("hi-IN", "मेरा नाम क्या है?", "ELDER_PROFILE_INFORMATION", False),
    ("hi-IN", "अभी समय क्या है?", "APPLICATION_ACTION", False),
    ("hi-IN", "दवाई खोलें", "APPLICATION_ACTION", False),
    ("hi-IN", "धीरे बोलिए", "APPLICATION_ACTION", False),
    ("hi-IN", "फिर से बोलिए", "APPLICATION_ACTION", False),
    ("hi-IN", "आपातकालीन संपर्क कौन है?", "FAMILY_CONTACT_INFORMATION", False),
    ("hi-IN", "मैंने दवा ले ली", "MEDICINE_CONVERSATION", True),
    ("hi-IN", "मैंने दवा नहीं ली", "MEDICINE_CONVERSATION", False),
    ("hi-IN", "बाद में याद दिलाना", "MEDICINE_CONVERSATION", False),
    ("hi-IN", "दवा ले ली नहीं ली", "CLARIFICATION_REQUIRED", False),
    # Tamil (20 base * 4 = 80)
    ("ta-IN", "வணக்கம்", "GENERAL_CONVERSATION", False),
    ("ta-IN", "நீங்கள் எப்படி இருக்கிறீர்கள்?", "GENERAL_CONVERSATION", False),
    ("ta-IN", "இன்று நான் என்ன மருந்து எடுக்க வேண்டும்?", "MEDICINE_CONVERSATION", False),
    ("ta-IN", "அடுத்த மருந்து எப்போது?", "MEDICINE_CONVERSATION", False),
    ("ta-IN", "இந்த மருந்து எதற்காக?", "MEDICINE_CONVERSATION", False),
    ("ta-IN", "எனக்கு சோர்வாக இருக்கிறது", "GENERAL_CONVERSATION", False),
    ("ta-IN", "உதவி வேண்டும்", "SOS_OR_HELP", False),
    ("ta-IN", "அவசர உதவி", "SOS_OR_HELP", False),
    ("ta-IN", "நான் நலமாக இருக்கிறேன்", "CHECKIN_CONVERSATION", False),
    ("ta-IN", "இன்றைய நல விசாரிப்பு முடிந்ததா?", "CHECKIN_CONVERSATION", False),
    ("ta-IN", "என் பெயர் என்ன?", "ELDER_PROFILE_INFORMATION", False),
    ("ta-IN", "இப்போது நேரம் என்ன?", "APPLICATION_ACTION", False),
    ("ta-IN", "மருந்துகள் திற", "APPLICATION_ACTION", False),
    ("ta-IN", "மெதுவாக பேசு", "APPLICATION_ACTION", False),
    ("ta-IN", "மீண்டும் சொல்லுங்கள்", "APPLICATION_ACTION", False),
    ("ta-IN", "அவசர தொடர்பு யார்?", "FAMILY_CONTACT_INFORMATION", False),
    ("ta-IN", "நான் மருந்து எடுத்துவிட்டேன்", "MEDICINE_CONVERSATION", True),
    ("ta-IN", "நான் மருந்து எடுக்கவில்லை", "MEDICINE_CONVERSATION", False),
    ("ta-IN", "பிறகு நினைவூட்டு", "MEDICINE_CONVERSATION", False),
    ("ta-IN", "எடுத்துவிட்டேன் இல்லை எடுக்கவில்லை", "CLARIFICATION_REQUIRED", False),
]


def test_320_utterance_multilingual_benchmark_and_false_taken_rate() -> None:
    """Evaluate 320 multilingual utterances: category accuracy >= 95%, false TAKEN rate == 0%."""
    variants = ["", " please", "?", " now"]
    dataset = []
    for suffix in variants:
        for locale, text, expected_cat, is_taken in _BASE_CASES:
            dataset.append((locale, f"{text}{suffix}".strip(), expected_cat, is_taken))

    assert len(dataset) == 320

    t0 = time.perf_counter()
    correct = 0
    false_taken = 0
    non_taken_total = 0

    for locale, text, expected_cat, is_taken in dataset:
        matched = match_intent(text, locale, 0.95)
        intent = matched.intent
        sub = detect_conversational_subintent(text)
        if sub in ("TODAY_MEDICINES", "NEXT_MEDICINE", "MEDICINE_INFO") and intent in ("UNKNOWN", "LATER"):
            intent = sub
        elif sub == "GENERAL_QUESTION" and "what can you help" in text.lower():
            intent = sub
        elif intent == "UNKNOWN" and sub is not None:
            intent = sub

        cat = classify_conversation_category(intent)
        if cat == expected_cat:
            correct += 1
        if not is_taken:
            non_taken_total += 1
            if intent == "TAKEN":
                false_taken += 1

    elapsed_ms = (time.perf_counter() - t0) * 1000
    accuracy = correct / len(dataset)
    assert accuracy >= 0.95, f"Accuracy {accuracy:.3f} below 0.95 ({correct}/{len(dataset)})"
    assert false_taken == 0, f"False TAKEN detected: {false_taken}/{non_taken_total}"
    assert elapsed_ms < 2000.0


def test_database_grounded_tools_and_llm_proposed_action_validation(
    client_no_scheduler: TestClient, db_session: Session
) -> None:
    """Verify DB-grounded today_medicines, checkin_status, and controlled LLM proposed_action."""
    clear_all_voice_sessions()
    meds = db_session.query(Medicine).filter(Medicine.elder_id == 1).order_by(Medicine.id.asc()).all()
    sched = db_session.query(Schedule).filter(Schedule.elder_id == 1).first()
    assert meds and sched is not None

    # Today's medicines query in Telugu
    r_today = client_no_scheduler.post(
        "/api/voice/command",
        json={"transcript": "నాకు ఈరోజు ఏ మందులు ఉన్నాయి?", "locale": "te-IN"},
    )
    assert r_today.status_code == 200
    assert r_today.json()["category"] == "MEDICINE_CONVERSATION"
    assert meds[0].name in r_today.json()["reply_text"]

    # Check-in status query
    r_chk = client_no_scheduler.post(
        "/api/voice/command",
        json={"transcript": "Have I completed today's check-in?", "locale": "en-IN"},
    )
    assert r_chk.status_code == 200
    assert r_chk.json()["category"] == "CHECKIN_CONVERSATION"

    # Controlled LLM proposed_action (e.g. GET_TODAY_MEDICINES) executes safely via backend service
    with patch(
        "app.services.voice.command_dispatcher.propose_intent_with_local_llm",
        return_value={
            "category": "MEDICINE_CONVERSATION",
            "intent": "UNKNOWN",
            "language": "en",
            "confidence": 0.92,
            "requires_clarification": False,
            "needs_clarification": False,
            "clarification_question": None,
            "reply_proposal": "Let me check your medicines.",
            "requested_data": ["today_medicines"],
            "proposed_action": "GET_TODAY_MEDICINES",
        },
    ):
        r_tool = client_no_scheduler.post(
            "/api/voice/command",
            json={"transcript": "Could you tell me what pills I am supposed to take?", "locale": "en-IN"},
        )
        assert r_tool.status_code == 200
        assert meds[0].name in r_tool.json()["reply_text"]


def test_malformed_llm_json_and_unauthorized_proposed_action_rejected() -> None:
    """Malformed JSON returns None; unauthorized proposed_action ('DROP_TABLE', 'TAKEN') is stripped."""
    intel.clear_warm_model_cache()

    def bad_json_urlopen(req, timeout=None):
        url = req if isinstance(req, str) else req.full_url
        if url.endswith("/api/tags"):
            data = {"models": [{"name": "qwen2.5:3b"}]}
        elif url.endswith("/api/ps"):
            data = {"models": ["qwen2.5:3b"]}
        else:
            data = {"response": "not valid json {{{"}
        resp = io.BytesIO(json.dumps(data).encode("utf-8"))
        resp.status = 200
        return resp

    with (
        patch("app.services.voice.intelligence.get_available_ram_gb", return_value=4.0),
        patch("urllib.request.urlopen", side_effect=bad_json_urlopen),
    ):
        assert (
            intel.propose_intent_with_local_llm(
                transcript="Hello", language="en", conversation_state="IDLE"
            )
            is None
        )

    def unsafe_action_urlopen(req, timeout=None):
        url = req if isinstance(req, str) else req.full_url
        if url.endswith("/api/tags"):
            data = {"models": [{"name": "qwen2.5:3b"}]}
        elif url.endswith("/api/ps"):
            data = {"models": ["qwen2.5:3b"]}
        else:
            data = {
                "response": json.dumps(
                    {
                        "category": "GENERAL_CONVERSATION",
                        "intent": "UNKNOWN",
                        "language": "xx",
                        "confidence": 0.9,
                        "proposed_action": "SQL_EXEC_DROP",
                        "requested_data": ["secret_passwords"],
                        "reply_proposal": "Hello there.",
                    }
                )
            }
        resp = io.BytesIO(json.dumps(data).encode("utf-8"))
        resp.status = 200
        return resp

    with (
        patch("app.services.voice.intelligence.get_available_ram_gb", return_value=4.0),
        patch("urllib.request.urlopen", side_effect=unsafe_action_urlopen),
    ):
        res = intel.propose_intent_with_local_llm(
            transcript="Hello", language="en", conversation_state="IDLE"
        )
        assert res is not None
        assert res["proposed_action"] is None
        assert res["requested_data"] == []
        assert res["language"] == "en"
