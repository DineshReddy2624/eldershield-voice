"""Simplified Medicine Reminder Workflow & Multilingual (te, hi, ta, en) regression tests."""

from datetime import timedelta

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.config import get_settings
from app.core.security import create_access_token
from app.core.time import utcnow
from app.models import AdultNotification, ElderFamilyLink, Medicine, MedicineLog, MedicineStatus, Schedule, User
from app.services.voice.conversation_manager import clear_all_voice_sessions


def _seed_med_log(db: Session) -> tuple[Medicine, MedicineLog]:
    now = utcnow()
    med = db.query(Medicine).filter(Medicine.elder_id == 1).order_by(Medicine.id.asc()).first()
    sched = db.query(Schedule).filter(Schedule.elder_id == 1).first()
    assert med is not None and sched is not None
    log = MedicineLog(
        elder_id=1,
        medicine_id=med.id,
        schedule_id=sched.id,
        scheduled_for=now,
        next_reminder_at=now,
        status=MedicineStatus.PENDING,
    )
    db.add(log)
    db.commit()
    db.refresh(log)
    return med, log


def test_workflow1_telugu_taken_immediate_no_extra_questions(
    client_no_scheduler: TestClient, db_session: Session
) -> None:
    """Workflow 1: Telugu TAKEN during active reminder completes immediately & stops conversation."""
    clear_all_voice_sessions()
    med, log = _seed_med_log(db_session)

    res = client_no_scheduler.post(
        "/api/voice/command",
        json={
            "transcript": "నేను మందు వేసుకున్నాను",
            "locale": "te-IN",
            "active_medicine_log_id": log.id,
            "active_question": "MEDICINE_PROMPT",
        },
    )
    assert res.status_code == 200
    body = res.json()
    assert body["intent"] == "TAKEN"
    assert body["state"] == "IDLE"
    assert body["requires_confirmation"] is False
    assert body["needs_clarification"] is False
    assert body["reply_text"] == "సరే, ధన్యవాదాలు!"

    db_session.refresh(log)
    assert log.status == MedicineStatus.TAKEN
    assert log.next_reminder_at is None
    assert log.responded_at is not None
    assert log.last_response_text == "నేను మందు వేసుకున్నాను"

    notif = (
        db_session.query(AdultNotification)
        .filter(AdultNotification.event_type == "MEDICINE_TAKEN", AdultNotification.medicine_log_id == log.id)
        .first()
    )
    assert notif is not None
    assert notif.original_transcript == "నేను మందు వేసుకున్నాను"


def test_workflow2_and_3_not_taken_10min_followup_then_taken_same_log(
    client_no_scheduler: TestClient, db_session: Session
) -> None:
    """Workflow 2 & 3: Telugu NOT_TAKEN schedules 10-min follow-up, then TAKEN closes same log."""
    clear_all_voice_sessions()
    _, log = _seed_med_log(db_session)
    t_before = utcnow()

    # Workflow 2: NOT_TAKEN -> automatic 10-minute follow-up, no extra questions
    r_not = client_no_scheduler.post(
        "/api/voice/command",
        json={
            "transcript": "నేను ఇంకా మందు వేసుకోలేదు",
            "locale": "te-IN",
            "active_medicine_log_id": log.id,
            "active_question": "MEDICINE_PROMPT",
        },
    )
    assert r_not.status_code == 200
    body_not = r_not.json()
    assert body_not["intent"] == "NOT_TAKEN"
    assert body_not["state"] == "IDLE"
    assert body_not["requires_confirmation"] is False
    assert body_not["needs_clarification"] is False
    assert body_not["action_result"]["notification_created"] is True

    db_session.refresh(log)
    assert log.status in (MedicineStatus.PENDING, MedicineStatus.LATER)
    assert log.delivery_status == "not_taken"
    assert log.next_reminder_at is not None
    assert log.next_reminder_at >= t_before + timedelta(minutes=9)
    assert db_session.query(MedicineLog).count() == 1

    # Repeated NOT_TAKEN replaces schedule on same log without creating duplicate MedicineLog
    r_not2 = client_no_scheduler.post(
        "/api/voice/command",
        json={
            "transcript": "ఇంకా తీసుకోలేదు",
            "locale": "te-IN",
            "active_medicine_log_id": log.id,
            "active_question": "MEDICINE_PROMPT",
        },
    )
    assert r_not2.status_code == 200
    assert db_session.query(MedicineLog).count() == 1

    # Workflow 3: After 10 minutes -> Elder says "మందు వేసుకున్నాను" -> updates same log to TAKEN
    r_taken = client_no_scheduler.post(
        "/api/voice/command",
        json={
            "transcript": "మందు వేసుకున్నాను",
            "locale": "te-IN",
            "active_medicine_log_id": log.id,
            "active_question": "MEDICINE_PROMPT",
        },
    )
    assert r_taken.status_code == 200
    assert r_taken.json()["intent"] == "TAKEN"
    assert r_taken.json()["state"] == "IDLE"
    assert r_taken.json()["requires_confirmation"] is False

    db_session.refresh(log)
    assert log.status == MedicineStatus.TAKEN
    assert log.next_reminder_at is None
    assert db_session.query(MedicineLog).count() == 1


def test_multilingual_taken_not_taken_refusal_and_manual_buttons(
    client_no_scheduler: TestClient, db_session: Session
) -> None:
    """Verify te/hi/ta/en TAKEN & NOT_TAKEN, negative 'take' safety, refusal, and manual endpoints."""
    for locale, taken_phrase, not_taken_phrase in [
        ("en-IN", "I finished my medicine", "I forgot to take it"),
        ("hi-IN", "पहले ही ले ली", "मैं दवा लेना भूल गया"),
        ("ta-IN", "ஏற்கனவே எடுத்துவிட்டேன்", "மருந்து எடுக்க மறந்துவிட்டேன்"),
        ("te-IN", "అవును వేసుకున్నాను", "నేను మందు మర్చిపోయాను"),
    ]:
        clear_all_voice_sessions()
        _, log = _seed_med_log(db_session)

        r_not = client_no_scheduler.post(
            "/api/voice/command",
            json={
                "transcript": not_taken_phrase,
                "locale": locale,
                "active_medicine_log_id": log.id,
                "active_question": "MEDICINE_PROMPT",
            },
        )
        assert r_not.status_code == 200
        assert r_not.json()["intent"] == "NOT_TAKEN"
        db_session.refresh(log)
        assert log.status in (MedicineStatus.PENDING, MedicineStatus.LATER)
        assert log.delivery_status == "not_taken"
        assert log.next_reminder_at is not None

        r_tak = client_no_scheduler.post(
            "/api/voice/command",
            json={
                "transcript": taken_phrase,
                "locale": locale,
                "active_medicine_log_id": log.id,
                "active_question": "MEDICINE_PROMPT",
            },
        )
        assert r_tak.status_code == 200
        assert r_tak.json()["intent"] == "TAKEN"
        db_session.refresh(log)
        assert log.status == MedicineStatus.TAKEN

    # Negative statement containing "take" + refusal never mark TAKEN
    clear_all_voice_sessions()
    _, log_ref = _seed_med_log(db_session)
    r_ref = client_no_scheduler.post(
        "/api/voice/command",
        json={"transcript": "I don't want to take it", "locale": "en-IN", "active_medicine_log_id": log_ref.id},
    )
    assert r_ref.status_code == 200
    assert r_ref.json()["intent"] == "MEDICINE_REFUSAL"
    db_session.refresh(log_ref)
    assert log_ref.status != MedicineStatus.TAKEN

    # Manual LATER and TAKEN buttons emit AdultNotifications just like voice!
    r_man_later = client_no_scheduler.post(
        f"/api/medicines/{log_ref.id}/respond",
        json={"action": "LATER", "response_method": "touch"},
    )
    assert r_man_later.status_code == 200
    assert r_man_later.json()["status"] == "LATER"
    assert (
        db_session.query(AdultNotification)
        .filter(AdultNotification.event_type == "MEDICINE_LATER", AdultNotification.medicine_log_id == log_ref.id)
        .count()
        == 1
    )

    r_man_taken = client_no_scheduler.post(
        f"/api/medicines/{log_ref.id}/respond",
        json={"action": "TAKEN", "response_method": "touch"},
    )
    assert r_man_taken.status_code == 200
    assert r_man_taken.json()["status"] == "TAKEN"
    assert (
        db_session.query(AdultNotification)
        .filter(AdultNotification.event_type == "MEDICINE_TAKEN", AdultNotification.medicine_log_id == log_ref.id)
        .count()
        == 1
    )


def test_dynamic_medicine_name_change_metformin_to_amlodipine(
    client_no_scheduler: TestClient, db_session: Session
) -> None:
    """Test 5: Updating medicine name to 'Amlodipine 5mg' updates subsequent reminder speech."""
    clear_all_voice_sessions()
    med, log = _seed_med_log(db_session)
    med.name = "Metformin 500mg"
    db_session.commit()

    r1 = client_no_scheduler.post(
        "/api/voice/command",
        json={"transcript": "ఏ మందు?", "locale": "te-IN"},
    )
    assert r1.status_code == 200
    assert "Metformin 500mg" in r1.json()["reply_text"]

    # Adult updates medicine name via PUT /api/medicines/{id}
    clear_all_voice_sessions()
    adult = User(
        email="adult-dyn@example.com",
        hashed_password="hashed",
        full_name="Adult User",
        role="family",
        is_email_verified=True,
    )
    db_session.add(adult)
    db_session.flush()
    db_session.add(ElderFamilyLink(elder_id=med.elder_id, user_id=adult.id))
    db_session.commit()
    tok = create_access_token(
        subject=str(adult.id),
        secret_key=get_settings().jwt_secret_key,
        extra_claims={"role": adult.role},
    )
    upd = client_no_scheduler.put(
        f"/api/medicines/{med.id}",
        headers={"Authorization": f"Bearer {tok}"},
        json={"name": "Amlodipine 5mg"},
    )
    assert upd.status_code == 200
    assert upd.json()["name"] == "Amlodipine 5mg"

    r2 = client_no_scheduler.post(
        "/api/voice/command",
        json={"transcript": "ఏ మందు?", "locale": "te-IN"},
    )
    assert r2.status_code == 200
    assert "Amlodipine 5mg" in r2.json()["reply_text"]
    assert "Metformin 500mg" not in r2.json()["reply_text"]
