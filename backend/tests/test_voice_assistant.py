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


def test_idempotent_schedule_creation_and_deduplication(db_session: Session) -> None:
    """Creating the same CHECKIN or MEDICINE schedule twice is idempotent."""
    from app.models import ScheduleKind
    from app.schemas.schedules import ScheduleCreateRequest
    from app.services.schedule_service import create_elder_schedule, deduplicate_schedules

    elder = db_session.get(ElderProfile, 1)
    assert elder is not None
    payload = ScheduleCreateRequest(kind=ScheduleKind.CHECKIN, scheduled_time="14:00", enabled=True)
    first = create_elder_schedule(elder, payload, db_session)
    second = create_elder_schedule(elder, payload, db_session)
    assert first.id == second.id

    checkin_count = (
        db_session.query(Schedule)
        .filter(Schedule.elder_id == 1, Schedule.kind == ScheduleKind.CHECKIN, Schedule.scheduled_time == "14:00")
        .count()
    )
    assert checkin_count == 1

    # DB-level unique index prevents duplicate CHECKIN slots directly
    import pytest
    from sqlalchemy.exc import IntegrityError

    db_session.add(Schedule(elder_id=1, kind=ScheduleKind.CHECKIN, scheduled_time="21:15", enabled=True))
    db_session.commit()
    db_session.add(Schedule(elder_id=1, kind=ScheduleKind.CHECKIN, scheduled_time="21:15", enabled=True))
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()
    assert deduplicate_schedules(db_session) == 0


def test_medicine_delivery_telemetry_voice_touch_and_missed(
    client_no_scheduler: TestClient, db_session: Session
) -> None:
    """Verify delivery telemetry, response_method (touch/voice), deferred_until, and missed tick."""
    from app.services import medicine_service

    clear_all_voice_sessions()
    now = utcnow()
    meds = db_session.query(Medicine).filter(Medicine.elder_id == 1).order_by(Medicine.id.asc()).all()
    sched = db_session.query(Schedule).filter(Schedule.elder_id == 1).first()
    assert len(meds) >= 2 and sched is not None

    log_touch = MedicineLog(
        elder_id=1,
        medicine_id=meds[0].id,
        schedule_id=sched.id,
        scheduled_for=now,
        next_reminder_at=now,
        status=MedicineStatus.PENDING,
    )
    log_voice = MedicineLog(
        elder_id=1,
        medicine_id=meds[1].id,
        schedule_id=sched.id,
        scheduled_for=now + timedelta(seconds=1),
        next_reminder_at=now + timedelta(seconds=1),
        status=MedicineStatus.PENDING,
    )
    db_session.add_all([log_touch, log_voice])
    db_session.commit()
    db_session.refresh(log_touch)
    db_session.refresh(log_voice)

    # 1. Delivery telemetry endpoint
    deliv = client_no_scheduler.post(
        f"/api/medicines/{log_touch.id}/delivery",
        json={"delivery_status": "speech_started"},
    )
    assert deliv.status_code == 200
    assert deliv.json()["delivery_status"] == "speech_started"
    db_session.refresh(log_touch)
    assert log_touch.triggered_at is not None

    # 2. Touch LATER response sets response_method="touch" and deferred_until
    touch_res = client_no_scheduler.post(
        f"/api/medicines/{log_touch.id}/respond",
        json={"action": "LATER", "response_method": "touch"},
    )
    assert touch_res.status_code == 200
    assert touch_res.json()["status"] == "LATER"
    assert touch_res.json()["response_method"] == "touch"
    assert touch_res.json()["deferred_until"] is not None

    # 3. Voice command TAKEN sets response_method="voice"
    ask = client_no_scheduler.post(
        "/api/voice/command",
        json={"transcript": f"I took {meds[1].name}", "locale": "en-IN"},
    )
    assert ask.status_code == 200
    confirm = client_no_scheduler.post(
        "/api/voice/command",
        json={"transcript": "yes", "locale": "en-IN"},
    )
    assert confirm.status_code == 200
    assert confirm.json()["action_result"]["status"] == "TAKEN"
    db_session.refresh(log_voice)
    assert log_voice.status == MedicineStatus.TAKEN
    assert log_voice.response_method == "voice"

    # 4. Tick transitions overdue PENDING -> retry -> MISSED_UNCONFIRMED with delivery_status="missed"
    log_missed = MedicineLog(
        elder_id=1,
        medicine_id=meds[0].id,
        schedule_id=sched.id,
        scheduled_for=now - timedelta(minutes=5),
        next_reminder_at=now - timedelta(seconds=30),
        status=MedicineStatus.PENDING,
        retry_count=0,
    )
    db_session.add(log_missed)
    db_session.commit()
    db_session.refresh(log_missed)

    medicine_service.tick(db_session, now=now)
    db_session.refresh(log_missed)
    assert log_missed.retry_count == 1
    assert log_missed.delivery_status == "triggered"

    medicine_service.tick(db_session, now=now + timedelta(minutes=5))
    db_session.refresh(log_missed)
    assert log_missed.status == MedicineStatus.MISSED_UNCONFIRMED
    assert log_missed.delivery_status == "missed"


def test_voice_providers_endpoint(client_no_scheduler: TestClient) -> None:
    """GET /api/voice/providers reports modular ASR/TTS engines without requiring API keys."""
    res = client_no_scheduler.get("/api/voice/providers")
    assert res.status_code == 200
    body = res.json()
    assert body["api_keys_required"] is False
    ids = {p["id"] for p in body["providers"]}
    assert {"faster_whisper", "vosk", "piper_tts", "browser_web_speech_asr", "browser_web_speech_tts"} <= ids


def test_voice_contextual_which_medicine_then_yes(
    client_no_scheduler: TestClient, db_session: Session
) -> None:
    """Natural follow-up ('Which medicine?' -> 'yes') preserves confirmation context."""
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

    ask_next = client_no_scheduler.post(
        "/api/voice/command",
        json={"transcript": "When is my next medicine?", "locale": "en-IN"},
    )
    assert ask_next.status_code == 200
    assert ask_next.json()["intent"] == "MEDICINE_STATUS"
    assert ask_next.json()["state"] == "AWAITING_CONFIRMATION"
    assert med.name in ask_next.json()["reply_text"]

    which = client_no_scheduler.post(
        "/api/voice/command",
        json={"transcript": "Which medicine?", "locale": "en-IN"},
    )
    assert which.status_code == 200
    assert which.json()["state"] == "AWAITING_CONFIRMATION"
    assert med.name in which.json()["reply_text"]

    yes = client_no_scheduler.post(
        "/api/voice/command",
        json={"transcript": "yes", "locale": "en-IN"},
    )
    assert yes.status_code == 200
    assert yes.json()["intent"] == "TAKEN"
    assert yes.json()["action_result"]["status"] == "TAKEN"
    db_session.refresh(log)
    assert log.status == MedicineStatus.TAKEN
    assert log.response_method == "voice"


def test_voice_transcribe_and_synthesize_validation_and_auth(
    client_no_scheduler: TestClient,
) -> None:
    """Verify /api/voice/transcribe and /api/voice/synthesize validation and production auth."""
    bad_tts = client_no_scheduler.post(
        "/api/voice/synthesize",
        json={"text": "Hello", "language": "xx"},
    )
    assert bad_tts.status_code == 422

    bad_asr_empty = client_no_scheduler.post(
        "/api/voice/transcribe",
        files={"file": ("empty.wav", b"", "audio/wav")},
    )
    assert bad_asr_empty.status_code == 422

    bad_asr_ext = client_no_scheduler.post(
        "/api/voice/transcribe",
        files={"file": ("bad.txt", b"not-audio", "text/plain")},
    )
    assert bad_asr_ext.status_code == 422

    prod_settings = Settings(
        _env_file=None,
        app_env="production",
        jwt_secret_key="prod-secret-key-for-local-speech-32b",
    )
    app.dependency_overrides[get_settings] = lambda: prod_settings
    try:
        unauth_tts = client_no_scheduler.post(
            "/api/voice/synthesize",
            json={"text": "Hello", "language": "en"},
        )
        assert unauth_tts.status_code == 401

        unauth_asr = client_no_scheduler.post(
            "/api/voice/transcribe",
            files={"file": ("test.wav", b"RIFF0000", "audio/wav")},
        )
        assert unauth_asr.status_code == 401
    finally:
        app.dependency_overrides.clear()
        get_settings.cache_clear()
