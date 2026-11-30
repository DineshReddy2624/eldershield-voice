"""Phase 11 tests: universal multilingual YES/NO medicine recognition, normalization, and sequential queue."""

from datetime import datetime, timedelta
from typing import Dict, Tuple
from zoneinfo import ZoneInfo

from fastapi.testclient import TestClient
import pytest
from sqlalchemy.orm import Session

from app.config import get_settings
from app.core.time import get_elder_today_window_utc, utcnow
from app.models import AdultNotification, MedicineLog, MedicineStatus
from app.services import medicine_service
from app.services.voice.conversation_manager import clear_all_voice_sessions
from app.services.voice.intent_engine import match_intent


def _register_and_create_elder(
    client: TestClient, email: str, language: str = "te"
) -> Tuple[int, Dict[str, str]]:
    resp = client.post(
        "/api/auth/register",
        json={
            "full_name": "Caregiver",
            "email": email,
            "password": "StrongPassword123!",
            "confirm_password": "StrongPassword123!",
            "preferred_language": "en",
        },
    )
    assert resp.status_code == 201, resp.text
    ver = client.post(
        "/api/auth/verify-otp",
        json={"email": email, "otp": resp.json()["demo_otp"]},
    )
    assert ver.status_code == 200, ver.text
    headers = {"Authorization": f"Bearer {ver.json()['access_token']}"}
    client.cookies.clear()

    res = client.post(
        "/api/elders",
        headers=headers,
        json={"display_name": "Lakshmi Devi", "language": language, "timezone": "Asia/Kolkata"},
    )
    assert res.status_code == 201, res.text
    return res.json()["id"], headers


def _ist_today_at(hour: int, minute: int) -> datetime:
    ist = ZoneInfo("Asia/Kolkata")
    local_today, _, _ = get_elder_today_window_utc("Asia/Kolkata", now_utc=utcnow())
    return datetime(local_today.year, local_today.month, local_today.day, hour, minute, tzinfo=ist).astimezone(
        ZoneInfo("UTC")
    )


def test_phase11_exact_screenshot_regression_sugar_tablets_telugu(
    client: TestClient, db_session: Session
) -> None:
    """Screenshot regression: Sugar Tablets + Telugu + 'తీసుకున్నాను' -> TAKEN, no clarification."""
    clear_all_voice_sessions()
    elder_id, headers = _register_and_create_elder(client, "p11-shot@example.com", language="te")
    client.post(
        f"/api/elders/{elder_id}/schedules",
        headers=headers,
        json={"kind": "MEDICINE", "medicine_name": "Sugar Tablets", "scheduled_time": "20:55"},
    )
    log_id = medicine_service.tick(db_session, now=_ist_today_at(20, 55), settings=get_settings())[0]

    res = client.post(
        "/api/voice/command",
        headers=headers,
        json={
            "elder_id": elder_id,
            "transcript": "తీసుకున్నాను",
            "locale": "te-IN",
            "active_question": "MEDICINE_PROMPT",
            "active_medicine_log_id": log_id,
        },
    )
    assert res.status_code == 200, res.text
    data = res.json()
    assert data["intent"] == "TAKEN"
    assert data["needs_clarification"] is False
    assert data["reply_text"] == "సరే, ధన్యవాదాలు!"
    assert data["action_result"]["status"] == "TAKEN"

    log = db_session.query(MedicineLog).filter(MedicineLog.id == log_id).first()
    assert log is not None
    assert log.status == MedicineStatus.TAKEN
    assert log.next_reminder_at is None

    notifs = db_session.query(AdultNotification).filter(AdultNotification.elder_id == elder_id).all()
    assert any(n.event_type == "MEDICINE_TAKEN" and n.medicine_name == "Sugar Tablets" for n in notifs)


@pytest.mark.parametrize(
    ("locale", "taken_phrases", "not_taken_phrases"),
    [
        (
            "te-IN",
            ["తీసుకున్నాను", "తీసుకున్న", "వేసుకున్నాను", "మాత్ర వేసుకున్నాను", "తీసేశాను", "అయిపోయింది", "తీసు\u200cకున్నాను."],
            ["తీసుకోలేదు", "ఇంకా వేసుకోలేదు", "మందు తీసుకోలేదు", "మర్చిపోయాను", "లేదు తీసుకోలేదు"],
        ),
        (
            "hi-IN",
            ["ले ली", "हाँ, ले ली", "दवा ले ली", "गोली ले ली", "दवा खा ली", "हो गया", "कर लिया"],
            ["नहीं ली", "अभी नहीं ली", "दवा नहीं ली", "गोली नहीं ली", "भूल गया", "अभी नहीं खाई"],
        ),
        (
            "ta-IN",
            ["எடுத்துவிட்டேன்", "எடுத்தேன்", "மருந்து எடுத்துவிட்டேன்", "மாத்திரை எடுத்துவிட்டேன்", "சாப்பிட்டுவிட்டேன்", "முடிந்தது"],
            ["எடுக்கவில்லை", "இன்னும் எடுக்கவில்லை", "மருந்து எடுக்கவில்லை", "மாத்திரை எடுக்கவில்லை", "மறந்துவிட்டேன்"],
        ),
        (
            "en-IN",
            ["Yes, I did", "I took it", "Already taken", "I swallowed it", "I had my tablet", "All done"],
            ["Not yet", "No, not yet", "I didn't take it", "I haven't taken my tablet", "I forgot to take it"],
        ),
    ],
)
def test_phase11_multilingual_lexicon_and_negation_safety(
    locale: str, taken_phrases: list[str], not_taken_phrases: list[str]
) -> None:
    """All YES/TAKEN and NO/NOT_TAKEN variants across te, hi, ta, en classify accurately with zero negation inversion."""
    for p in taken_phrases:
        got = match_intent(p, locale).intent
        assert got in ("TAKEN", "CONFIRM_YES"), f"{locale} {p!r} -> {got}"
        assert got != "NOT_TAKEN"

    for p in not_taken_phrases:
        got = match_intent(p, locale).intent
        assert got in ("NOT_TAKEN", "CONFIRM_NO"), f"{locale} {p!r} -> {got}"
        assert got != "TAKEN"


def test_phase11_sequential_three_medicine_workflow_and_isolation(
    client: TestClient, db_session: Session
) -> None:
    """Sequential workflow: Dolo 650 (YES) -> Sugar Tablets (NO) -> Metformin 500mg (YES) keeps all 3 independent."""
    clear_all_voice_sessions()
    elder_id, headers = _register_and_create_elder(client, "p11-seq@example.com", language="te")

    for name, t_str in [("Dolo 650", "08:00"), ("Sugar Tablets", "08:00"), ("Metformin 500mg", "08:05")]:
        r = client.post(
            f"/api/elders/{elder_id}/schedules",
            headers=headers,
            json={"kind": "MEDICINE", "medicine_name": name, "scheduled_time": t_str, "confirm_overlap": True},
        )
        assert r.status_code == 201, r.text

    log_ids = medicine_service.tick(db_session, now=_ist_today_at(8, 5), settings=get_settings())
    assert len(log_ids) == 3

    logs = db_session.query(MedicineLog).filter(MedicineLog.id.in_(log_ids)).order_by(MedicineLog.id.asc()).all()
    dolo_log, sugar_log, met_log = logs[0], logs[1], logs[2]

    # 1. Dolo 650 -> YES ("అవును")
    r1 = client.post(
        "/api/voice/command",
        headers=headers,
        json={
            "elder_id": elder_id,
            "transcript": "అవును",
            "locale": "te-IN",
            "active_question": "MEDICINE_PROMPT",
            "active_medicine_log_id": dolo_log.id,
        },
    )
    assert r1.status_code == 200
    assert r1.json()["intent"] == "TAKEN"

    # 2. Sugar Tablets -> NO ("లేదు")
    r2 = client.post(
        "/api/voice/command",
        headers=headers,
        json={
            "elder_id": elder_id,
            "transcript": "లేదు",
            "locale": "te-IN",
            "active_question": "MEDICINE_PROMPT",
            "active_medicine_log_id": sugar_log.id,
        },
    )
    assert r2.status_code == 200
    assert r2.json()["intent"] == "NOT_TAKEN"

    # 3. Metformin 500mg -> YES ("తీసుకున్నాను")
    r3 = client.post(
        "/api/voice/command",
        headers=headers,
        json={
            "elder_id": elder_id,
            "transcript": "తీసుకున్నాను",
            "locale": "te-IN",
            "active_question": "MEDICINE_PROMPT",
            "active_medicine_log_id": met_log.id,
        },
    )
    assert r3.status_code == 200
    assert r3.json()["intent"] == "TAKEN"

    db_session.refresh(dolo_log)
    db_session.refresh(sugar_log)
    db_session.refresh(met_log)
    assert dolo_log.status == MedicineStatus.TAKEN
    assert sugar_log.status == MedicineStatus.PENDING
    assert sugar_log.delivery_status == "not_taken"
    assert sugar_log.next_reminder_at is not None
    assert met_log.status == MedicineStatus.TAKEN

    notifs = db_session.query(AdultNotification).filter(AdultNotification.elder_id == elder_id).all()
    assert any(n.event_type == "MEDICINE_TAKEN" and n.medicine_name == "Dolo 650" for n in notifs)
    assert any(n.event_type == "MEDICINE_NOT_TAKEN" and n.medicine_name == "Sugar Tablets" for n in notifs)
    assert any(n.event_type == "MEDICINE_TAKEN" and n.medicine_name == "Metformin 500mg" for n in notifs)


def test_phase11_standalone_yes_without_active_prompt_does_not_mark_taken(
    client: TestClient, db_session: Session
) -> None:
    """Idle 'Yes' / 'అవును' without an active medicine prompt must not mark any medicine TAKEN."""
    clear_all_voice_sessions()
    elder_id, headers = _register_and_create_elder(client, "p11-idle@example.com", language="te")
    client.post(
        f"/api/elders/{elder_id}/schedules",
        headers=headers,
        json={"kind": "MEDICINE", "medicine_name": "Dolo 650", "scheduled_time": "08:00"},
    )
    log_id = medicine_service.tick(db_session, now=_ist_today_at(8, 0), settings=get_settings())[0]

    res = client.post(
        "/api/voice/command",
        headers=headers,
        json={"elder_id": elder_id, "transcript": "అవును", "locale": "te-IN"},
    )
    assert res.status_code == 200
    assert res.json()["intent"] != "TAKEN"
    log = db_session.query(MedicineLog).filter(MedicineLog.id == log_id).first()
    assert log is not None
    assert log.status == MedicineStatus.PENDING
