"""Idempotent deterministic Demo Mode database seeding."""

import logging
from sqlalchemy.orm import Session

from app.models import (
    DemoProfile,
    ElderProfile,
    FamilyContact,
    Medicine,
    Schedule,
    ScheduleKind,
)

logger = logging.getLogger("eldershield.seed")

DEMO_PAIRING_CODE = "DEMO-PAIR-1001"


def seed_demo_data(db: Session) -> None:
    """
    Seed deterministic fake demo data idempotently.

    - Preserves initial DemoProfile rows when `demo_profiles` is empty.
    - Seeds 1 elder, 3 contacts (priorities 1-3), 2 medicines, 2 schedules
      (1 MEDICINE, 1 CHECKIN), and 1 pairing code when `elder_profiles` is empty.
    """
    if db.query(DemoProfile).count() == 0:
        demo_records = [
            DemoProfile(
                name="Lakshmi Devi",
                role="elder",
                preferred_language="te",
                status_note="Morning check-in pending (Demo)",
            ),
            DemoProfile(
                name="Ramesh Kumar",
                role="elder",
                preferred_language="hi",
                status_note="All systems normal (Demo)",
            ),
            DemoProfile(
                name="Meenakshi Sundaram",
                role="elder",
                preferred_language="ta",
                status_note="Evening reminder scheduled (Demo)",
            ),
            DemoProfile(
                name="Ananya Reddy",
                role="family",
                preferred_language="en",
                status_note="Primary caregiver (Demo)",
            ),
        ]
        db.add_all(demo_records)
        db.commit()
        logger.info("Seeded %d demo_profiles records.", len(demo_records))

    if db.query(ElderProfile).count() > 0:
        return

    elder = ElderProfile(
        display_name="Lakshmi Devi",
        language="te",
        timezone="Asia/Kolkata",
        pairing_code=DEMO_PAIRING_CODE,
        pairing_used_at=None,
    )
    db.add(elder)
    db.flush()

    contacts = [
        FamilyContact(
            elder_id=elder.id,
            name="Ananya Demo",
            phone="+91 00000 00001",
            priority=1,
            preferred_language="te",
            enabled=True,
        ),
        FamilyContact(
            elder_id=elder.id,
            name="Kiran Demo",
            phone="+91 00000 00002",
            priority=2,
            preferred_language="en",
            enabled=True,
        ),
        FamilyContact(
            elder_id=elder.id,
            name="Meera Demo",
            phone="+91 00000 00003",
            priority=3,
            preferred_language="hi",
            enabled=True,
        ),
    ]
    db.add_all(contacts)

    med_morning = Medicine(
        elder_id=elder.id,
        name="Metformin (Demo)",
        dosage_label="500 mg",
        instructions="Take after breakfast with water",
        active=True,
    )
    med_evening = Medicine(
        elder_id=elder.id,
        name="Amlodipine (Demo)",
        dosage_label="5 mg",
        instructions="Take after dinner",
        active=True,
    )
    db.add_all([med_morning, med_evening])
    db.flush()

    schedules = [
        Schedule(
            elder_id=elder.id,
            kind=ScheduleKind.MEDICINE,
            medicine_id=med_morning.id,
            scheduled_time="08:00",
            timezone="Asia/Kolkata",
            enabled=True,
        ),
        Schedule(
            elder_id=elder.id,
            kind=ScheduleKind.CHECKIN,
            medicine_id=None,
            scheduled_time="09:00",
            timezone="Asia/Kolkata",
            enabled=True,
        ),
    ]
    db.add_all(schedules)
    db.commit()
    logger.info(
        "Seeded deterministic demo elder dataset (1 elder, %d contacts, 2 medicines, %d schedules).",
        len(contacts),
        len(schedules),
    )
