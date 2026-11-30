"""Phase 7 Step 2 tests: 9-category routing, closed-reminder recovery, multi-turn pronouns, and safety."""

from datetime import timedelta
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.time import get_elder_today_window_utc, utcnow
from app.models import AdultNotification, DailyCheckin, ElderProfile, Medicine, MedicineLog, MedicineStatus, Schedule, SosIncident
from app.services.voice.conversation_manager import clear_all_voice_sessions, get_voice_session


def _seed_med_log(
    db: Session,
    *,
    elder_id: int = 1,
    med_index: int = 0,
    status: MedicineStatus = MedicineStatus.PENDING,
) -> tuple[Medicine, MedicineLog]:
    now = utcnow()
    elder = db.query(ElderProfile).filter(ElderProfile.id == elder_id).first()
    tz_name = elder.timezone if elder is not None else "Asia/Kolkata"
    _, day_start_utc, day_end_utc = get_elder_today_window_utc(tz_name, now_utc=now)
    # Keep seeded logs strictly inside the elder's local today window even near midnight IST
    scheduled_for = min(
        now + timedelta(seconds=med_index + 5),
        day_end_utc - timedelta(seconds=60 - med_index),
    )
    if scheduled_for < day_start_utc:
        scheduled_for = day_start_utc + timedelta(minutes=med_index + 1)

    meds = db.query(Medicine).filter(Medicine.elder_id == elder_id).order_by(Medicine.id.asc()).all()
    sched = db.query(Schedule).filter(Schedule.elder_id == elder_id).first()
    assert len(meds) > med_index and sched is not None
    med = meds[med_index]
    log = MedicineLog(
        elder_id=elder_id,
        medicine_id=med.id,
        schedule_id=sched.id,
        scheduled_for=scheduled_for,
        next_reminder_at=scheduled_for,
        status=status,
    )
    db.add(log)
    db.commit()
    db.refresh(log)
    return med, log


def test_all_nine_categories_and_multilingual_natural_questions(
    client_no_scheduler: TestClient, db_session: Session
) -> None:
    """Verify all 9 routing categories and natural Telugu, Hindi, Tamil, and English utterances."""
    clear_all_voice_sessions()
    _seed_med_log(db_session, med_index=0, status=MedicineStatus.PENDING)

    # 1. APPLICATION_ACTION
    r_app = client_no_scheduler.post(
        "/api/voice/command",
        json={"transcript": "What time is it?", "locale": "en-IN"},
    )
    assert r_app.status_code == 200
    assert r_app.json()["category"] == "APPLICATION_ACTION"

    # 2. MEDICINE_CONVERSATION (Telugu natural next-medicine query)
    r_med = client_no_scheduler.post(
        "/api/voice/command",
        json={"transcript": "తర్వాత ఏ మందు ఉంది?", "locale": "te-IN"},
    )
    assert r_med.status_code == 200
    assert r_med.json()["category"] == "MEDICINE_CONVERSATION"

    # 3. CHECKIN_CONVERSATION
    r_chk = client_no_scheduler.post(
        "/api/voice/command",
        json={"transcript": "I am fine today", "locale": "en-IN"},
    )
    assert r_chk.status_code == 200
    assert r_chk.json()["category"] == "CHECKIN_CONVERSATION"
    assert db_session.query(DailyCheckin).count() >= 1

    # 4. ELDER_PROFILE_INFORMATION
    r_prof = client_no_scheduler.post(
        "/api/voice/command",
        json={"transcript": "What is my name?", "locale": "en-IN"},
    )
    assert r_prof.status_code == 200
    assert r_prof.json()["category"] == "ELDER_PROFILE_INFORMATION"

    # 5. FAMILY_CONTACT_INFORMATION
    r_fam = client_no_scheduler.post(
        "/api/voice/command",
        json={"transcript": "Who is my emergency contact?", "locale": "en-IN"},
    )
    assert r_fam.status_code == 200
    assert r_fam.json()["category"] == "FAMILY_CONTACT_INFORMATION"

    # 6. GENERAL_CONVERSATION (Hindi / Tamil / English)
    for locale, phrase in [
        ("en-IN", "How are you?"),
        ("hi-IN", "आप कैसे हैं?"),
        ("ta-IN", "நீங்கள் எப்படி இருக்கிறீர்கள்?"),
    ]:
        r_gen = client_no_scheduler.post(
            "/api/voice/command",
            json={"transcript": phrase, "locale": locale},
        )
        assert r_gen.status_code == 200
        assert r_gen.json()["category"] == "GENERAL_CONVERSATION"
        assert r_gen.json()["needs_clarification"] is False

    # 7. CLARIFICATION_REQUIRED (via AMBIGUOUS)
    r_clar = client_no_scheduler.post(
        "/api/voice/command",
        json={"transcript": "I took it, no I did not take it", "locale": "en-IN"},
    )
    assert r_clar.status_code == 200
    assert r_clar.json()["category"] == "CLARIFICATION_REQUIRED"
    assert r_clar.json()["needs_clarification"] is True

    # 8. UNKNOWN (with Ollama unavailable)
    with patch("app.services.voice.command_dispatcher.propose_intent_with_local_llm", return_value=None):
        r_unk = client_no_scheduler.post(
            "/api/voice/command",
            json={"transcript": "blorp zibble qwerty", "locale": "en-IN"},
        )
        assert r_unk.status_code == 200
        assert r_unk.json()["category"] == "UNKNOWN"

    # 9. SOS_OR_HELP (immediate deterministic interruption even if Ollama down)
    with patch("app.services.voice.command_dispatcher.propose_intent_with_local_llm", return_value=None):
        r_sos = client_no_scheduler.post(
            "/api/voice/command",
            json={"transcript": "Emergency help", "locale": "en-IN"},
        )
        assert r_sos.status_code == 200
        assert r_sos.json()["category"] == "SOS_OR_HELP"
        assert r_sos.json()["state"] == "SOS_ACTIVE"
        assert db_session.get(SosIncident, r_sos.json()["action_result"]["incident_id"]) is not None


def test_closed_reminder_recovery_next_medicine_general_and_no_duplicate_taken(
    client_no_scheduler: TestClient, db_session: Session
) -> None:
    """Closed reminder must not block next-medicine/general questions or create duplicate TAKEN logs."""
    clear_all_voice_sessions()
    med1, closed_log = _seed_med_log(db_session, med_index=0, status=MedicineStatus.TAKEN)
    med2, _ = _seed_med_log(db_session, med_index=1, status=MedicineStatus.PENDING)

    # 1. Closed reminder followed by Telugu next-medicine query (must NOT raise 409)
    r_next = client_no_scheduler.post(
        "/api/voice/command",
        json={
            "transcript": "తర్వాత ఏ మందు ఉంది?",
            "locale": "te-IN",
            "active_medicine_log_id": closed_log.id,
        },
    )
    assert r_next.status_code == 200
    assert r_next.json()["category"] == "MEDICINE_CONVERSATION"
    assert med2.name in r_next.json()["reply_text"]

    # 2. Multi-turn follow-up pronoun: "ఈ మందు దేనికి ఉపయోగపడుతుంది?"
    r_info = client_no_scheduler.post(
        "/api/voice/command",
        json={"transcript": "ఈ మందు దేనికి ఉపయోగపడుతుంది?", "locale": "te-IN"},
    )
    assert r_info.status_code == 200
    assert med2.name in r_info.json()["reply_text"]

    # 3. Closed reminder followed by general question (must NOT raise 409)
    r_gen = client_no_scheduler.post(
        "/api/voice/command",
        json={
            "transcript": "How are you?",
            "locale": "en-IN",
            "active_medicine_log_id": closed_log.id,
        },
    )
    assert r_gen.status_code == 200
    assert r_gen.json()["category"] == "GENERAL_CONVERSATION"

    # 4. Already TAKEN medicine when no pending logs remain -> warm reply, NO duplicate notifications
    db_session.query(MedicineLog).filter(MedicineLog.status == MedicineStatus.PENDING).update(
        {"status": MedicineStatus.TAKEN}
    )
    db_session.commit()
    notif_before = db_session.query(AdultNotification).count()
    logs_before = db_session.query(MedicineLog).count()

    r_again = client_no_scheduler.post(
        "/api/voice/command",
        json={"transcript": "I already took my medicine", "locale": "en-IN"},
    )
    assert r_again.status_code == 200
    assert r_again.json()["category"] == "MEDICINE_CONVERSATION"
    assert db_session.query(AdultNotification).count() == notif_before
    assert db_session.query(MedicineLog).count() == logs_before


def test_not_taken_later_and_cross_elder_isolation(
    client_no_scheduler: TestClient, db_session: Session
) -> None:
    """NOT_TAKEN never becomes TAKEN; LATER schedules deferral; Elder 2 memory stays isolated."""
    clear_all_voice_sessions()
    _, log = _seed_med_log(db_session, med_index=0, status=MedicineStatus.PENDING)

    r_not = client_no_scheduler.post(
        "/api/voice/command",
        json={"transcript": "I have not taken my medicine", "locale": "en-IN"},
    )
    assert r_not.status_code == 200
    assert r_not.json()["intent"] == "NOT_TAKEN"
    db_session.refresh(log)
    assert log.status != MedicineStatus.TAKEN

    r_later = client_no_scheduler.post(
        "/api/voice/command",
        json={"transcript": "Remind me in 15 minutes", "locale": "en-IN"},
    )
    assert r_later.status_code == 200
    assert r_later.json()["intent"] == "LATER"
    db_session.refresh(log)
    assert log.status == MedicineStatus.LATER

    # Cross-elder isolation check
    elder2 = ElderProfile(display_name="Second Elder", language="te", timezone="Asia/Kolkata")
    db_session.add(elder2)
    db_session.commit()
    db_session.refresh(elder2)

    s1 = get_voice_session("demo", 1)
    s2 = get_voice_session("demo", elder2.id)
    assert len(s1.turns) > 0
    assert len(s2.turns) == 0
    assert s2.last_referenced_medicine_name is None
