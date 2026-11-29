"""Tests for SQLAlchemy 2.x domain models, constraints, indexes, enums, and UTCDateTime."""

from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import inspect, text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import (
    AckToken,
    CheckinStatus,
    DailyCheckin,
    ElderFamilyLink,
    ElderProfile,
    FamilyContact,
    IncidentEvent,
    IncidentStatus,
    Medicine,
    MedicineLog,
    MedicineStatus,
    NotificationLog,
    Schedule,
    ScheduleKind,
    SosIncident,
    User,
)


def _create_elder(db: Session, suffix: str = "1") -> ElderProfile:
    elder = ElderProfile(
        display_name=f"Lakshmi Devi {suffix}",
        language="te",
        timezone="Asia/Kolkata",
        pairing_code=f"PAIR-{suffix}",
    )
    db.add(elder)
    db.commit()
    db.refresh(elder)
    return elder


def test_all_tables_and_indexes_created(db_engine: Engine) -> None:
    """All 13 tables and required performance indexes are created cleanly."""
    inspector = inspect(db_engine)
    table_names = set(inspector.get_table_names())
    expected_tables = {
        "users",
        "demo_profiles",
        "elder_profiles",
        "elder_family_links",
        "family_contacts",
        "medicines",
        "schedules",
        "medicine_logs",
        "sos_incidents",
        "incident_events",
        "daily_checkins",
        "ack_tokens",
        "notification_logs",
    }
    assert expected_tables.issubset(table_names)

    expected_indexes = {
        "sos_incidents": "ix_sos_incidents_status_next_escalation",
        "medicine_logs": "ix_medicine_logs_status_next_reminder",
        "daily_checkins": "ix_daily_checkins_status_scheduled_for",
        "incident_events": "ix_incident_events_incident_id",
        "family_contacts": "ix_family_contacts_elder_id",
    }
    for table, idx_name in expected_indexes.items():
        index_names = {idx["name"] for idx in inspector.get_indexes(table)}
        assert idx_name in index_names, f"Missing index {idx_name} on {table}"


def test_family_contact_unique_priority_and_range_check(db_session: Session) -> None:
    """UNIQUE(elder_id, priority) and CHECK priority BETWEEN 1 AND 3 are enforced."""
    elder = _create_elder(db_session, "contact")

    c1 = FamilyContact(
        elder_id=elder.id,
        name="Ananya Reddy",
        phone="+919000000001",
        priority=1,
        preferred_language="en",
    )
    db_session.add(c1)
    db_session.commit()

    # Duplicate priority for same elder rejected
    dup_priority = FamilyContact(
        elder_id=elder.id,
        name="Ravi Reddy",
        phone="+919000000002",
        priority=1,
        preferred_language="te",
    )
    db_session.add(dup_priority)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()

    # Priority 4 rejected by CHECK constraint
    out_of_range = FamilyContact(
        elder_id=elder.id,
        name="Out Of Range",
        phone="+919000000004",
        priority=4,
        preferred_language="en",
    )
    db_session.add(out_of_range)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_foreign_keys_enforced(db_session: Session) -> None:
    """PRAGMA foreign_keys is ON and invalid foreign keys raise IntegrityError."""
    assert db_session.execute(text("PRAGMA foreign_keys")).scalar() == 1

    orphan_contact = FamilyContact(
        elder_id=999999,
        name="Orphan Contact",
        phone="+919000000099",
        priority=1,
        preferred_language="en",
    )
    db_session.add(orphan_contact)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()

    orphan_link = ElderFamilyLink(user_id=999999, elder_id=999999)
    db_session.add(orphan_link)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_enums_stored_as_strings(db_session: Session) -> None:
    """Enums persist as plain strings in DB and hydrate back as (str, Enum) values."""
    elder = _create_elder(db_session, "enum")
    med = Medicine(elder_id=elder.id, name="Metformin", dosage_label="500 mg")
    db_session.add(med)
    db_session.flush()

    sched = Schedule(
        elder_id=elder.id,
        kind=ScheduleKind.MEDICINE,
        medicine_id=med.id,
        scheduled_time="08:00",
        timezone="Asia/Kolkata",
    )
    db_session.add(sched)
    db_session.flush()

    scheduled_for = datetime(2026, 11, 29, 2, 30, tzinfo=timezone.utc)
    med_log = MedicineLog(
        elder_id=elder.id,
        medicine_id=med.id,
        schedule_id=sched.id,
        status=MedicineStatus.MISSED_UNCONFIRMED,
        scheduled_for=scheduled_for,
    )
    incident = SosIncident(
        elder_id=elder.id,
        status=IncidentStatus.PENDING_CANCEL,
        current_level=0,
    )
    checkin = DailyCheckin(
        elder_id=elder.id,
        scheduled_for=scheduled_for,
        status=CheckinStatus.UNCONFIRMED,
    )
    db_session.add_all([med_log, incident, checkin])
    db_session.commit()

    raw_sched_kind = db_session.execute(
        text("SELECT kind FROM schedules WHERE id = :id"), {"id": sched.id}
    ).scalar_one()
    raw_med_status = db_session.execute(
        text("SELECT status FROM medicine_logs WHERE id = :id"), {"id": med_log.id}
    ).scalar_one()
    raw_inc_status = db_session.execute(
        text("SELECT status FROM sos_incidents WHERE id = :id"), {"id": incident.id}
    ).scalar_one()
    raw_chk_status = db_session.execute(
        text("SELECT status FROM daily_checkins WHERE id = :id"), {"id": checkin.id}
    ).scalar_one()

    assert raw_sched_kind == "MEDICINE"
    assert raw_med_status == "MISSED_UNCONFIRMED"
    assert raw_inc_status == "PENDING_CANCEL"
    assert raw_chk_status == "UNCONFIRMED"

    db_session.expire_all()
    loaded_incident = db_session.get(SosIncident, incident.id)
    assert loaded_incident is not None
    assert loaded_incident.status == IncidentStatus.PENDING_CANCEL
    assert isinstance(loaded_incident.status, str)


def test_datetimes_read_back_timezone_aware_utc(db_session: Session) -> None:
    """UTCDateTime normalizes naive/offset inputs on write and returns UTC-aware datetimes on read."""
    ist = timezone(timedelta(hours=5, minutes=30))
    ist_time = datetime(2026, 11, 29, 14, 0, 0, tzinfo=ist)  # 08:30 UTC
    naive_time = datetime(2026, 11, 29, 9, 15, 0)  # normalized to 09:15 UTC

    elder = ElderProfile(
        display_name="UTC Elder",
        language="hi",
        timezone="Asia/Kolkata",
        pairing_code="PAIR-UTC-1",
        pairing_used_at=ist_time,
    )
    db_session.add(elder)
    db_session.flush()

    contact = FamilyContact(
        elder_id=elder.id,
        name="Contact One",
        phone="+919111111111",
        priority=1,
        preferred_language="hi",
    )
    db_session.add(contact)
    db_session.flush()

    incident = SosIncident(
        elder_id=elder.id,
        status=IncidentStatus.OPEN,
        current_level=1,
        next_escalation_at=naive_time,
        acknowledged_at=ist_time,
    )
    db_session.add(incident)
    db_session.flush()

    event = IncidentEvent(
        incident_id=incident.id,
        event="CONTACT_1_NOTIFIED",
        contact_id=contact.id,
        level=1,
        event_time=ist_time,
    )
    ack = AckToken(
        token_hash="sha256-test-hash-value",
        incident_id=incident.id,
        contact_id=contact.id,
        expires_at=naive_time,
    )
    notif = NotificationLog(
        incident_id=incident.id,
        contact_id=contact.id,
        created_at=ist_time,
    )
    db_session.add_all([event, ack, notif])
    db_session.commit()
    db_session.expire_all()

    loaded_elder = db_session.get(ElderProfile, elder.id)
    loaded_inc = db_session.get(SosIncident, incident.id)
    loaded_evt = db_session.get(IncidentEvent, event.id)
    loaded_ack = db_session.get(AckToken, ack.id)
    loaded_notif = db_session.get(NotificationLog, notif.id)

    assert loaded_elder is not None and loaded_elder.pairing_used_at is not None
    assert loaded_elder.pairing_used_at.tzinfo == timezone.utc
    assert loaded_elder.pairing_used_at.hour == 8
    assert loaded_elder.pairing_used_at.minute == 30
    assert loaded_elder.created_at.tzinfo == timezone.utc

    assert loaded_inc is not None
    assert loaded_inc.next_escalation_at is not None
    assert loaded_inc.next_escalation_at.tzinfo == timezone.utc
    assert loaded_inc.next_escalation_at.hour == 9
    assert loaded_inc.next_escalation_at.minute == 15
    assert loaded_inc.acknowledged_at is not None
    assert loaded_inc.acknowledged_at.tzinfo == timezone.utc

    assert loaded_evt is not None and loaded_evt.event_time.tzinfo == timezone.utc
    assert loaded_ack is not None and loaded_ack.expires_at.tzinfo == timezone.utc
    assert loaded_notif is not None and loaded_notif.created_at.tzinfo == timezone.utc


def test_unique_constraints_prevent_duplicate_logs_checkins_and_links(
    db_session: Session,
) -> None:
    """Duplicate (schedule_id, scheduled_for), (elder_id, scheduled_for), and (user_id, elder_id) are rejected."""
    elder = _create_elder(db_session, "uniq")
    user = User(
        full_name="Family Caregiver",
        email="caregiver@example.com",
        hashed_password="pbkdf2_sha256$1$salt$hash",
        role="family",
        preferred_language="en",
    )
    db_session.add(user)
    db_session.flush()

    db_session.add(ElderFamilyLink(user_id=user.id, elder_id=elder.id))
    db_session.commit()
    db_session.add(ElderFamilyLink(user_id=user.id, elder_id=elder.id))
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()

    med = Medicine(elder_id=elder.id, name="Aspirin", dosage_label="75 mg")
    db_session.add(med)
    db_session.flush()

    sched = Schedule(
        elder_id=elder.id,
        kind=ScheduleKind.MEDICINE,
        medicine_id=med.id,
        scheduled_time="09:00",
        timezone="Asia/Kolkata",
    )
    db_session.add(sched)
    db_session.flush()

    slot = datetime(2026, 11, 29, 3, 30, tzinfo=timezone.utc)
    db_session.add(
        MedicineLog(
            elder_id=elder.id,
            medicine_id=med.id,
            schedule_id=sched.id,
            scheduled_for=slot,
        )
    )
    db_session.commit()

    # Duplicate (schedule_id, scheduled_for) must fail
    db_session.add(
        MedicineLog(
            elder_id=elder.id,
            medicine_id=med.id,
            schedule_id=sched.id,
            scheduled_for=slot,
        )
    )
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()

    # Duplicate (elder_id, scheduled_for) for daily check-in must fail
    db_session.add(DailyCheckin(elder_id=elder.id, scheduled_for=slot))
    db_session.commit()
    db_session.add(DailyCheckin(elder_id=elder.id, scheduled_for=slot))
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()
