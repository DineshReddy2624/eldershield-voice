"""SosIncident SQLAlchemy ORM model for persisted SOS escalation workflow state."""

from datetime import datetime
from typing import Optional

from sqlalchemy import ForeignKey, Index, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.time import utcnow
from app.database.session import Base
from app.models.enums import IncidentStatus
from app.models.types import UTCDateTime, str_enum_column


class SosIncident(Base):
    """Persists an SOS incident, escalation level, deadline, and acknowledgement metadata."""

    __tablename__ = "sos_incidents"
    __table_args__ = (
        Index("ix_sos_incidents_status_next_escalation", "status", "next_escalation_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    elder_id: Mapped[int] = mapped_column(
        ForeignKey("elder_profiles.id", ondelete="CASCADE"), nullable=False, index=True
    )
    status: Mapped[IncidentStatus] = mapped_column(
        str_enum_column(IncidentStatus),
        nullable=False,
        default=IncidentStatus.PENDING_CANCEL,
    )
    current_level: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    next_escalation_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime(), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), default=utcnow, nullable=False
    )
    acknowledged_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime(), nullable=True)
    acknowledged_by: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    contact_interval_sec_override: Mapped[Optional[int]] = mapped_column(
        Integer, nullable=True, default=None
    )
