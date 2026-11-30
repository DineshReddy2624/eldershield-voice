"""Phase 4 tests: multilingual intelligence engine, Telugu contextual flows, SOS deterministic fallback, and memory controls."""

from datetime import timedelta
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.core.time import utcnow
from app.main import app
from app.models import DailyCheckin, Medicine, MedicineLog, MedicineStatus, Schedule, SosIncident
from app.services.voice.conversation_manager import clear_all_voice_sessions


def _seed_pending_med(db: Session, med_index: int = 0) -> tuple[Medicine, MedicineLog]:
    now = utcnow()
    meds = db.query(Medicine).filter(Medicine.elder_id == 1).order_by(Medicine.id.asc()).all()
    sched = db.query(Schedule).filter(Schedule.elder_id == 1).first()
    assert len(meds) > med_index and sched is not None
    med = meds[med_index]
    log = MedicineLog(
        elder_id=1,
        medicine_id=med.id,
        schedule_id=sched.id,
        scheduled_for=now + timedelta(seconds=med_index),
        next_reminder_at=now,
        status=MedicineStatus.PENDING,
    )
    db.add(log)
    db.commit()
    db.refresh(log)
    return med, log


def test_telugu_medicine_taken_later_help_and_context_flows(
    client_no_scheduler: TestClient, db_session: Session
) -> None:
    """Test Telugu TAKEN ('తీసుకున్నాను'), LATER ('ఇంకా తీసుకోలేదు'), HELP, and 'ఏ మందు?' -> 'తీసుకున్నాను'."""
    clear_all_voice_sessions()
    med, log1 = _seed_pending_med(db_session, 0)

    # 1. Contextual 'ఏ మందు?' followed by 'తీసుకున్నాను' + 'అవును'
    q_res = client_no_scheduler.post(
        "/api/voice/command",
        json={"transcript": "ఏ మందు?", "locale": "te-IN"},
    )
    assert q_res.status_code == 200
    assert q_res.json()["state"] == "AWAITING_CONFIRMATION"
    assert med.name in q_res.json()["reply_text"]

    taken_res = client_no_scheduler.post(
        "/api/voice/command",
        json={"transcript": "తీసుకున్నాను", "locale": "te-IN"},
    )
    assert taken_res.status_code == 200
    assert taken_res.json()["intent"] == "TAKEN"
    assert taken_res.json()["state"] == "AWAITING_CONFIRMATION"

    yes_res = client_no_scheduler.post(
        "/api/voice/command",
        json={"transcript": "అవును", "locale": "te-IN"},
    )
    assert yes_res.status_code == 200
    assert yes_res.json()["action_result"]["status"] == "TAKEN"
    db_session.refresh(log1)
    assert log1.status == MedicineStatus.TAKEN
    assert log1.response_method == "voice"

    # 2. Telugu LATER ('తర్వాత గుర్తు చేయి')
    clear_all_voice_sessions()
    _, log2 = _seed_pending_med(db_session, 1)
    later_res = client_no_scheduler.post(
        "/api/voice/command",
        json={"transcript": "తర్వాత గుర్తు చేయి", "locale": "te-IN"},
    )
    assert later_res.status_code == 200
    assert later_res.json()["intent"] == "LATER"
    assert later_res.json()["action_result"]["status"] == "LATER"
    db_session.refresh(log2)
    assert log2.status == MedicineStatus.LATER

    # 3. Telugu HELP ('నాకు సహాయం కావాలి')
    clear_all_voice_sessions()
    help_res = client_no_scheduler.post(
        "/api/voice/command",
        json={"transcript": "నాకు సహాయం కావాలి", "locale": "te-IN"},
    )
    assert help_res.status_code == 200
    assert help_res.json()["intent"] == "HELP"
    assert help_res.json()["state"] == "AWAITING_CONFIRMATION"


def test_hindi_tamil_english_confirmations_checkin_and_contacts(
    client_no_scheduler: TestClient, db_session: Session
) -> None:
    """Verify Hindi, Tamil, English medicine confirmations, check-in, and contact lookup."""
    for locale, phrase in [
        ("hi-IN", "मैंने दवा ले ली"),
        ("ta-IN", "நான் மருந்து எடுத்துவிட்டேன்"),
        ("en-IN", "I already took my medicine"),
    ]:
        clear_all_voice_sessions()
        _, log = _seed_pending_med(db_session, 0)
        ask = client_no_scheduler.post(
            "/api/voice/command",
            json={"transcript": phrase, "locale": locale},
        )
        assert ask.status_code == 200
        assert ask.json()["state"] == "AWAITING_CONFIRMATION"
        conf = client_no_scheduler.post("/api/voice/confirm", json={})
        assert conf.status_code == 200
        assert conf.json()["action_result"]["status"] == "TAKEN"
        db_session.refresh(log)
        assert log.status == MedicineStatus.TAKEN

    # Daily safety check-in
    clear_all_voice_sessions()
    chk = client_no_scheduler.post(
        "/api/voice/command",
        json={"transcript": "I am fine", "locale": "en-IN"},
    )
    assert chk.status_code == 200
    assert chk.json()["intent"] == "SAFE"
    assert db_session.query(DailyCheckin).count() >= 1

    # Family contact lookup
    contact = client_no_scheduler.post(
        "/api/voice/command",
        json={"transcript": "Who is my emergency contact?", "locale": "en-IN"},
    )
    assert contact.status_code == 200
    assert contact.json()["intent"] == "CONTACT_INFO"
    assert contact.json()["action_result"]["contact_name"]


def test_sos_works_deterministically_when_llm_unavailable_and_ambiguous_never_takes(
    client_no_scheduler: TestClient, db_session: Session
) -> None:
    """SOS executes deterministically even if Ollama is down; ambiguous speech never marks TAKEN."""
    clear_all_voice_sessions()
    _, log = _seed_pending_med(db_session, 0)

    with patch(
        "app.services.voice.command_dispatcher.propose_intent_with_local_llm",
        return_value=None,
    ):
        ambig = client_no_scheduler.post(
            "/api/voice/command",
            json={"transcript": "hmm maybe something", "locale": "en-IN"},
        )
        assert ambig.status_code == 200
        assert ambig.json()["intent"] == "UNKNOWN"
        db_session.refresh(log)
        assert log.status == MedicineStatus.PENDING

        sos = client_no_scheduler.post(
            "/api/voice/command",
            json={"transcript": "Tell my family I need help", "locale": "en-IN"},
        )
        assert sos.status_code == 200
        assert sos.json()["intent"] == "SOS"
        assert sos.json()["state"] == "SOS_ACTIVE"
        assert db_session.get(SosIncident, sos.json()["action_result"]["incident_id"]) is not None


def test_voice_memory_and_unload_endpoints(client_no_scheduler: TestClient) -> None:
    """Verify /api/voice/memory and /api/voice/models/unload honor auth and return RAM telemetry."""
    mem = client_no_scheduler.get("/api/voice/memory")
    assert mem.status_code == 200
    assert "process_rss_mb" in mem.json()

    unload = client_no_scheduler.post("/api/voice/models/unload")
    assert unload.status_code == 200
    assert unload.json()["asr_loaded"] is False
    assert unload.json()["tts_loaded_languages"] == []

    prod_settings = Settings(
        _env_file=None,
        app_env="production",
        jwt_secret_key="prod-secret-key-for-phase4-mem-32b",
    )
    app.dependency_overrides[get_settings] = lambda: prod_settings
    try:
        unauth = client_no_scheduler.post("/api/voice/models/unload")
        assert unauth.status_code == 401
    finally:
        app.dependency_overrides.clear()
        get_settings.cache_clear()
