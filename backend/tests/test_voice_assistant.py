"""Tests for the multilingual voice assistant pipeline across te, hi, ta, and en."""

from datetime import timedelta

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.main import app
from app.core.time import utcnow
from app.models import DailyCheckin, ElderProfile, Medicine, MedicineLog, MedicineStatus, Schedule, SosIncident
from app.services.voice.conversation_manager import clear_all_voice_sessions


def test_voice_languages_and_session_lifecycle(client_no_scheduler: TestClient) -> None:
    """GET /api/voice/languages returns 4 languages and session endpoints track state."""
    clear_all_voice_sessions()
    langs = client_no_scheduler.get("/api/voice/languages")
    assert langs.status_code == 200
    codes = {item["code"] for item in langs.json()["languages"]}
    assert codes == {"en", "te", "hi", "ta"}

    sess = client_no_scheduler.get("/api/voice/session")
    assert sess.status_code == 200
    assert sess.json()["state"] == "IDLE"

    reset = client_no_scheduler.post("/api/voice/session/reset", json={})
    assert reset.status_code == 200
    assert reset.json()["state"] == "IDLE"


def test_voice_multilingual_commands_across_all_4_languages(
    client_no_scheduler: TestClient, db_session: Session
) -> None:
    """Test Telugu, Hindi, Tamil, and English commands against real backend state."""
    clear_all_voice_sessions()
    now = utcnow()
    meds = db_session.query(Medicine).filter(Medicine.elder_id == 1).order_by(Medicine.id.asc()).all()
    sched = db_session.query(Schedule).filter(Schedule.elder_id == 1).first()
    assert len(meds) >= 2 and sched is not None
    for idx, m in enumerate(meds[:2]):
        db_session.add(
            MedicineLog(
                elder_id=1,
                medicine_id=m.id,
                schedule_id=sched.id,
                scheduled_for=now + timedelta(seconds=idx),
                status=MedicineStatus.PENDING,
            )
        )
    db_session.commit()

    # 1. Telugu: check medicines -> disambiguate when 2 medicines are pending
    te_med = client_no_scheduler.post(
        "/api/voice/command",
        json={"transcript": "ఈరోజు నా మందులు ఏమిటి?", "locale": "te-IN"},
    )
    assert te_med.status_code == 200
    assert te_med.json()["intent"] == "MEDICINE_STATUS"
    assert te_med.json()["state"] == "DISAMBIGUATE_MEDICINE"

    # 2. Hindi: check-in safe -> updates DailyCheckin in DB
    hi_safe = client_no_scheduler.post(
        "/api/voice/command",
        json={"transcript": "मैं ठीक हूँ", "locale": "hi-IN"},
    )
    assert hi_safe.status_code == 200
    assert hi_safe.json()["intent"] == "SAFE"
    assert hi_safe.json()["action_result"]["status"] == "SAFE"
    assert db_session.query(DailyCheckin).count() >= 1

    # 3. Tamil: emergency contact lookup -> reads real FamilyContact
    ta_contact = client_no_scheduler.post(
        "/api/voice/command",
        json={"transcript": "குடும்ப எண்", "locale": "ta-IN"},
    )
    assert ta_contact.status_code == 200
    assert ta_contact.json()["intent"] == "CONTACT_INFO"
    assert ta_contact.json()["action_result"]["contact_name"]

    # 4. English: medicine taken requires confirmation, then confirm updates DB
    clear_all_voice_sessions()
    taken_ask = client_no_scheduler.post(
        "/api/voice/command",
        json={"transcript": "I took Amlodipine", "locale": "en-IN"},
    )
    assert taken_ask.status_code == 200
    assert taken_ask.json()["requires_confirmation"] is True
    assert taken_ask.json()["state"] == "AWAITING_CONFIRMATION"

    confirm = client_no_scheduler.post(
        "/api/voice/command",
        json={"transcript": "yes", "locale": "en-IN"},
    )
    assert confirm.status_code == 200
    assert confirm.json()["intent"] == "TAKEN"
    assert confirm.json()["action_result"]["status"] == "TAKEN"
    med_log = db_session.get(MedicineLog, confirm.json()["action_result"]["medicine_log_id"])
    assert med_log is not None and med_log.status.value == "TAKEN"

    # 5. Deferral (LATER)
    later = client_no_scheduler.post(
        "/api/voice/command",
        json={"transcript": "remind me later", "locale": "en-IN"},
    )
    assert later.status_code == 200
    assert later.json()["intent"] == "LATER"
    assert later.json()["action_result"]["status"] == "LATER"


def test_voice_sos_trigger_cancel_navigation_and_controls(
    client_no_scheduler: TestClient, db_session: Session
) -> None:
    """Test immediate SOS trigger, cancel, repeat, slower speech, language switch, and unknown."""
    clear_all_voice_sessions()

    # SOS triggers immediately
    sos = client_no_scheduler.post(
        "/api/voice/command",
        json={"transcript": "emergency", "locale": "en-IN"},
    )
    assert sos.status_code == 200
    assert sos.json()["intent"] == "SOS"
    assert sos.json()["state"] == "SOS_ACTIVE"
    inc_id = sos.json()["action_result"]["incident_id"]
    assert db_session.get(SosIncident, inc_id) is not None

    # Cancel within cancel window
    cancel = client_no_scheduler.post(
        "/api/voice/command",
        json={"transcript": "cancel emergency", "locale": "en-IN"},
    )
    assert cancel.status_code == 200
    assert cancel.json()["intent"] == "CANCEL"
    assert cancel.json()["action_result"]["status"] == "CANCELLED"

    # Speak slower & repeat
    slow = client_no_scheduler.post(
        "/api/voice/command",
        json={"transcript": "speak slowly", "locale": "en-IN"},
    )
    assert slow.status_code == 200
    assert slow.json()["speech_rate"] == "slow"

    rep = client_no_scheduler.post(
        "/api/voice/command",
        json={"transcript": "repeat that", "locale": "en-IN"},
    )
    assert rep.status_code == 200
    assert rep.json()["reply_text"] == slow.json()["reply_text"]

    # Navigation
    nav = client_no_scheduler.post(
        "/api/voice/command",
        json={"transcript": "open medicines", "locale": "en-IN"},
    )
    assert nav.status_code == 200
    assert nav.json()["navigation_target"] == "/elder#medicines"

    # Language switch persists to ElderProfile
    lang_sw = client_no_scheduler.post(
        "/api/voice/command",
        json={"transcript": "speak telugu", "locale": "en-IN"},
    )
    assert lang_sw.status_code == 200
    assert lang_sw.json()["language"] == "te"
    elder = db_session.get(ElderProfile, 1)
    assert elder is not None and elder.language == "te"

    # Unknown fallback
    unk = client_no_scheduler.post(
        "/api/voice/command",
        json={"transcript": "blabberish unknown words", "locale": "en-IN"},
    )
    assert unk.status_code == 200
    assert unk.json()["intent"] == "UNKNOWN"


def test_voice_command_requires_auth_outside_demo_mode(
    client_no_scheduler: TestClient,
) -> None:
    """Outside demo mode, unauthenticated callers cannot execute voice commands."""
    prod_settings = Settings(_env_file=None, app_env="production", jwt_secret_key="prod-secret-key-for-test")
    app.dependency_overrides[get_settings] = lambda: prod_settings
    try:
        res = client_no_scheduler.post(
            "/api/voice/command",
            json={"transcript": "emergency", "locale": "en-IN"},
        )
        assert res.status_code == 401
    finally:
        app.dependency_overrides.clear()
        get_settings.cache_clear()
