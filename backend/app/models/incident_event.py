"""IncidentEvent SQLAlchemy ORM model for SOS timeline audit events."""

from datetime import datetime
from typing import Optional

from sqlalchemy import ForeignKey, Index, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.time import utcnow
from app.database.session import Base
from app.models.types import UTCDateTime


class IncidentEvent(Base):
    """Records a discrete SOS escalation, notification, or resolution timeline event."""

    __tablename__ = "incident_events"
    __table_args__ = (
        Index("ix_incident_events_incident_id", "incident_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    incident_id: Mapped[int] = mapped_column(
        ForeignKey("sos_incidents.id", ondelete="CASCADE"), nullable=False
    )
    event: Mapped[str] = mapped_column(String(64), nullable=False)
    contact_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("family_contacts.id", ondelete="SET NULL"), nullable=True
    )
    level: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    channel: Mapped[str] = mapped_column(String(32), nullable=False, default="DEMO_SIMULATED")
    delivery_status: Mapped[str] = mapped_column(String(32), nullable=False, default="SIMULATED")
    event_time: Mapped[datetime] = mapped_column(
        UTCDateTime(), default=utcnow, nullable=False
    )
