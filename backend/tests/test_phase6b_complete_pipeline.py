"""Phase 6B tests: 4-language negative responses, exact rescheduled time, custom delays, and BP active context."""

from datetime import timedelta

from fastapi.testclient import TestClient
import pytest

from app.config import Settings
from app.core.time import utcnow
from app.models import ElderProfile, Medicine, MedicineLog, MedicineStatus, Schedule, ScheduleKind
from app.services import medicine_service
from app.services.voice.conversation_manager import clear_all_voice_sessions
from app.services.voice.intent_engine import extract_delay_minutes, match_intent
from app.services.voice.language_processor import normalize_transcript


@pytest.mark.parametrize(
    ("lang", "locale", "no_phrase", "taken_phrase"),
    [
        ("te", "te-IN", "లేదు.", "తీసుకున్నాను."),
        ("hi", "hi-IN", "नहीं।", "दवा ले ली।"),
        ("ta", "ta-IN", "இல்லை.", "எடுத்துக்கொண்டேன்."),
        ("en", "en-IN", "No.", "Yes, I took it."),
    ],
)
def test_phase6b_complete_bp_reminder_flow_all_4_languages(
    client_no_scheduler: TestClient,
    db_session,
    lang: str,
    locale: str,
    no_phrase: str,
    taken_phrase: str,
) -> None:
    clear_all_voice_sessions()

    elder = db_session.query(ElderProfile).first()
    assert elder is not None
    elder.language = lang
    elder.timezone = "Asia/Kolkata"

    bp_med = Medicine(elder_id=elder.id, name="BP", dosage_label="1 tab")
    gas_med = Medicine(elder_id=elder.id, name="Gas Tablet", dosage_label="1 tab")
    db_session.add_all([bp_med, gas_med])
    db_session.flush()

    bp_sched = Schedule(
        elder_id=elder.id,
        medicine_id=bp_med.id,
        kind=ScheduleKind.MEDICINE,
        scheduled_time="20:50",
        enabled=True,
    )
    gas_sched = Schedule(
        elder_id=elder.id,
        medicine_id=gas_med.id,
        kind=ScheduleKind.MEDICINE,
        scheduled_time="20:55",
        enabled=True,
    )
    db_session.add_all([bp_sched, gas_sched])
    db_session.flush()

    bp_log = MedicineLog(
        elder_id=elder.id,
        medicine_id=bp_med.id,
        schedule_id=bp_sched.id,
        status=MedicineStatus.PENDING,
        scheduled_for=utcnow(),
    )
    gas_log = MedicineLog(
        elder_id=elder.id,
        medicine_id=gas_med.id,
        schedule_id=gas_sched.id,
        status=MedicineStatus.PENDING,
        scheduled_for=utcnow(),
    )
    db_session.add_all([bp_log, gas_log])
    db_session.commit()

    # 1. Elder says NO to active BP reminder -> NOT_TAKEN on BP log, 10-min follow-up, exact clock time
    r_no = client_no_scheduler.post(
        "/api/voice/command",
        json={
            "transcript": no_phrase,
            "locale": locale,
            "elder_id": elder.id,
            "active_medicine_log_id": bp_log.id,
            "active_question": "MEDICINE_PROMPT",
        },
    )
    assert r_no.status_code == 200
    body = r_no.json()
    assert body["intent"] == "NOT_TAKEN"
    assert body["state"] == "IDLE"
    assert body["action_result"]["medicine_log_id"] == bp_log.id
    assert body["action_result"]["next_reminder_local_time"] in body["reply_text"]

    db_session.refresh(bp_log)
    db_session.refresh(gas_log)
    assert bp_log.status == MedicineStatus.PENDING
    assert bp_log.delivery_status == "not_taken"
    assert bp_log.next_reminder_at is not None
    assert gas_log.status == MedicineStatus.PENDING
    assert gas_log.next_reminder_at is None

    # 2. 10 minutes later, tick re-triggers the same BP dose
    reprompt_at = bp_log.next_reminder_at + timedelta(seconds=2)
    touched = medicine_service.tick(
        db=db_session,
        now=reprompt_at,
        settings=Settings(_env_file=None, medicine_later_min=15, medicine_followup_min=10, medicine_no_response_sec=30),
    )
    assert bp_log.id in touched

    # 3. Elder says TAKEN -> BP log becomes TAKEN and follow-ups cancelled
    r_taken = client_no_scheduler.post(
        "/api/voice/command",
        json={
            "transcript": taken_phrase,
            "locale": locale,
            "elder_id": elder.id,
            "active_medicine_log_id": bp_log.id,
            "active_question": "MEDICINE_PROMPT",
        },
    )
    assert r_taken.status_code == 200
    assert r_taken.json()["intent"] == "TAKEN"
    db_session.refresh(bp_log)
    assert bp_log.status == MedicineStatus.TAKEN
    assert bp_log.next_reminder_at is None


def test_phase6b_custom_delays_and_context_b_no_to_timing(
    client_no_scheduler: TestClient, db_session
) -> None:
    clear_all_voice_sessions()

    assert extract_delay_minutes(normalize_transcript("Remind me in 5 minutes.")) == 5
    assert extract_delay_minutes(normalize_transcript("Give me 15 minutes.")) == 15
    assert extract_delay_minutes(normalize_transcript("గంట తర్వాత గుర్తు చేయి.")) == 60
    assert extract_delay_minutes(normalize_transcript("పది నిమిషాల తర్వాత గుర్తు చేయి.")) == 10
    assert match_intent("Remind me in 5 minutes.", "en-IN").entities.get("delay_minutes") == "5"

    elder = db_session.query(ElderProfile).first()
    med = db_session.query(Medicine).filter(Medicine.elder_id == elder.id).first()
    sched = db_session.query(Schedule).filter(Schedule.medicine_id == med.id).first()
    log = MedicineLog(
        elder_id=elder.id,
        medicine_id=med.id,
        schedule_id=sched.id,
        status=MedicineStatus.PENDING,
        scheduled_for=utcnow(),
    )
    db_session.add(log)
    db_session.commit()

    # Custom 5-minute delay
    r_5m = client_no_scheduler.post(
        "/api/voice/command",
        json={
            "transcript": "Remind me in 5 minutes.",
            "locale": "en-IN",
            "elder_id": elder.id,
            "active_medicine_log_id": log.id,
            "active_question": "MEDICINE_PROMPT",
        },
    )
    assert r_5m.status_code == 200
    assert r_5m.json()["intent"] == "LATER"
    db_session.refresh(log)
    assert abs((log.next_reminder_at - log.responded_at) - timedelta(minutes=5)) < timedelta(seconds=2)
