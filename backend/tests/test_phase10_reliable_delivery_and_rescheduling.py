"""Phase 10 tests: reliable reminder delivery, 60s timeout, repeated 10-min follow-ups, multilingual voice, and delivery failure."""

from datetime import datetime, timedelta
from typing import Dict, Tuple
from zoneinfo import ZoneInfo

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.config import get_settings
from app.core.time import get_elder_today_window_utc, utcnow
from app.models import AdultNotification, MedicineLog, MedicineStatus
from app.services import events, medicine_service
from app.services.voice.conversation_manager import clear_all_voice_sessions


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


def test_phase10_original_60s_timeout_and_repeated_10min_followups(
    client: TestClient, db_session: Session
) -> None:
    """Tests A-D: 20:05 trigger -> 20:06 MISSED_UNCONFIRMED -> 20:16 follow-up #2 -> 20:17 missed -> 20:27 follow-up #3."""
    elder_id, headers = _register_and_create_elder(client, "p10-loop@example.com", language="te")

    created = client.post(
        f"/api/elders/{elder_id}/schedules",
        headers=headers,
        json={"kind": "MEDICINE", "medicine_name": "Gas Tablet", "scheduled_time": "20:05"},
    )
    assert created.status_code == 201
    sched = created.json()

    published_events = []
    orig_publish = events.publish

    def capture_publish(e_id: int, event_name: str, payload: dict) -> None:
        if e_id == elder_id:
            published_events.append((event_name, payload))
        orig_publish(e_id, event_name, payload)

    events.publish = capture_publish
    try:
        settings = get_settings().model_copy(
            update={"medicine_no_response_sec": 60, "medicine_max_retries": 0, "medicine_followup_min": 10}
        )
        t_2005 = _ist_today_at(20, 5)
        touched_1 = medicine_service.tick(db_session, now=t_2005, settings=settings)
        assert len(touched_1) == 1
        log_id = touched_1[0]

        log = db_session.query(MedicineLog).filter(MedicineLog.id == log_id).first()
        assert log is not None
        assert log.status == MedicineStatus.PENDING
        assert log.attempt_count == 1
        assert log.delivery_status == "dispatched"
        assert log.delivery_event_id is not None
        assert any(
            ev == "medicine_update"
            and p.get("event") in ("prompt", "reminder")
            and p.get("medicine_name") == "Gas Tablet"
            and p.get("scheduled_time") == "20:05"
            for ev, p in published_events
        )

        # 20:06 (60s window expired with no response) -> MISSED_UNCONFIRMED + next_reminder_at = 20:16
        t_2006 = t_2005 + timedelta(seconds=60)
        medicine_service.tick(db_session, now=t_2006, settings=settings)
        db_session.refresh(log)
        assert log.status == MedicineStatus.MISSED_UNCONFIRMED
        assert log.missed_count == 1
        assert log.next_reminder_at == t_2006 + timedelta(minutes=10)

        # 20:16 -> 10-min follow-up Attempt #2
        t_2016 = t_2006 + timedelta(minutes=10)
        medicine_service.tick(db_session, now=t_2016, settings=settings)
        db_session.refresh(log)
        assert log.status == MedicineStatus.PENDING
        assert log.attempt_count == 2
        att2_event_id = log.delivery_event_id
        assert att2_event_id != f"med-due-{sched['id']}-{int(t_2005.timestamp())}"

        # 20:17 -> missed again -> next_reminder_at = 20:27
        t_2017 = t_2016 + timedelta(seconds=60)
        medicine_service.tick(db_session, now=t_2017, settings=settings)
        db_session.refresh(log)
        assert log.status == MedicineStatus.MISSED_UNCONFIRMED
        assert log.missed_count == 2
        assert log.next_reminder_at == t_2017 + timedelta(minutes=10)

        # 20:27 -> 10-min follow-up Attempt #3
        t_2027 = t_2017 + timedelta(minutes=10)
        medicine_service.tick(db_session, now=t_2027, settings=settings)
        db_session.refresh(log)
        assert log.status == MedicineStatus.PENDING
        assert log.attempt_count == 3
        assert log.delivery_event_id != att2_event_id

        # Same MedicineLog preserved (no duplicate rows) and Adult notifications created for each attempt
        assert db_session.query(MedicineLog).filter(MedicineLog.schedule_id == sched["id"]).count() == 1
        notifs = db_session.query(AdultNotification).filter(AdultNotification.elder_id == elder_id).all()
        assert sum(1 for n in notifs if n.event_type == "MEDICINE_REMINDER_TRIGGERED") == 1
        assert sum(1 for n in notifs if n.event_type == "MEDICINE_REMINDER_MISSED") == 2
        assert sum(1 for n in notifs if n.event_type == "MEDICINE_FOLLOWUP_TRIGGERED") == 2
    finally:
        events.publish = orig_publish


def test_phase10_multilingual_taken_and_not_taken_acceptance(
    client: TestClient, db_session: Session
) -> None:
    """Tests E & F: TAKEN thank-you and NOT_TAKEN 10-min confirmation across te, hi, ta, en."""
    cases = [
        ("te", "వేసుకున్నాను.", "సరే, ధన్యవాదాలు!", "ఇంకా వేసుకోలేదు.", "10 నిమిషాల తర్వాత"),
        ("hi", "ले ली।", "ठीक है, धन्यवाद!", "अभी नहीं ली।", "10 मिनट बाद"),
        ("ta", "எடுத்துவிட்டேன்.", "சரி, நன்றி!", "இன்னும் எடுக்கவில்லை.", "10 நிமிடங்களுக்குப் பிறகு"),
        ("en", "Taken.", "Okay, thank you!", "Not yet.", "10 minutes"),
    ]
    for lang, taken_phrase, expected_thanks, not_taken_phrase, expected_delay_hint in cases:
        clear_all_voice_sessions()
        elder_id, headers = _register_and_create_elder(client, f"p10-{lang}@example.com", language=lang)
        sched = client.post(
            f"/api/elders/{elder_id}/schedules",
            headers=headers,
            json={"kind": "MEDICINE", "medicine_name": "Gas Tablet", "scheduled_time": "20:05"},
        ).json()
        t_2005 = _ist_today_at(20, 5)
        log_id = medicine_service.tick(db_session, now=t_2005, settings=get_settings())[0]

        # First respond NOT_TAKEN
        nt_res = client.post(
            "/api/voice/command",
            headers=headers,
            json={
                "elder_id": elder_id,
                "transcript": not_taken_phrase,
                "locale": f"{lang}-IN",
                "active_question": "MEDICINE_PROMPT",
                "active_medicine_log_id": log_id,
            },
        )
        assert nt_res.status_code == 200, nt_res.text
        assert nt_res.json()["intent"] == "NOT_TAKEN"
        assert "Gas Tablet" in nt_res.json()["reply_text"]
        assert expected_delay_hint in nt_res.json()["reply_text"]

        # Re-trigger 10-min follow-up then respond TAKEN
        medicine_service.tick(db_session, now=t_2005 + timedelta(minutes=11), settings=get_settings())
        tk_res = client.post(
            "/api/voice/command",
            headers=headers,
            json={
                "elder_id": elder_id,
                "transcript": taken_phrase,
                "locale": f"{lang}-IN",
                "active_question": "MEDICINE_PROMPT",
                "active_medicine_log_id": log_id,
            },
        )
        assert tk_res.status_code == 200, tk_res.text
        assert tk_res.json()["intent"] == "TAKEN"
        assert tk_res.json()["reply_text"] == expected_thanks

        log = db_session.query(MedicineLog).filter(MedicineLog.id == log_id).first()
        assert log is not None
        assert log.status == MedicineStatus.TAKEN
        assert log.next_reminder_at is None
        assert log.acknowledged_at is not None


def test_phase10_delivery_failure_records_honest_status_and_notifies_adult(
    client: TestClient, db_session: Session
) -> None:
    """Test I: delivery_failed is recorded honestly and notifies Adult without claiming delivered."""
    elder_id, headers = _register_and_create_elder(client, "p10-fail@example.com", language="te")
    client.post(
        f"/api/elders/{elder_id}/schedules",
        headers=headers,
        json={"kind": "MEDICINE", "medicine_name": "Gas Tablet", "scheduled_time": "20:05"},
    )
    log_id = medicine_service.tick(db_session, now=_ist_today_at(20, 5), settings=get_settings())[0]

    fail_res = client.post(
        f"/api/medicines/{log_id}/delivery",
        headers=headers,
        json={"delivery_status": "delivery_failed"},
    )
    assert fail_res.status_code == 200, fail_res.text

    log = db_session.query(MedicineLog).filter(MedicineLog.id == log_id).first()
    assert log is not None
    assert log.delivery_status == "delivery_failed"
    assert log.displayed_at is None

    notifs = db_session.query(AdultNotification).filter(AdultNotification.elder_id == elder_id).all()
    assert any(n.event_type == "MEDICINE_DELIVERY_FAILED" and n.medicine_name == "Gas Tablet" for n in notifs)


def test_phase10_clipped_telugu_taken_and_short_yes_no_variants(
    client: TestClient, db_session: Session
) -> None:
    """Clipped ASR variants like 'తీసుకున్న' and short 'అవును'/'లేదు' work reliably during MEDICINE_PROMPT."""
    for idx, (phrase, expected_intent, expected_status) in enumerate(
        [
            ("తీసుకున్న", "TAKEN", MedicineStatus.TAKEN),
            ("వేసుకున్న", "TAKEN", MedicineStatus.TAKEN),
            ("అవును", "TAKEN", MedicineStatus.TAKEN),
        ]
    ):
        clear_all_voice_sessions()
        elder_id, headers = _register_and_create_elder(client, f"p10-clip-{idx}@example.com", language="te")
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
                "transcript": phrase,
                "locale": "te-IN",
                "active_question": "MEDICINE_PROMPT",
                "active_medicine_log_id": log_id,
            },
        )
        assert res.status_code == 200, res.text
        assert res.json()["intent"] == expected_intent
        log = db_session.query(MedicineLog).filter(MedicineLog.id == log_id).first()
        assert log is not None
        assert log.status == expected_status
