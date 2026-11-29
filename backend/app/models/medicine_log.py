"""MedicineLog SQLAlchemy ORM model tracking scheduled medicine reminder state."""

from datetime import datetime
from typing import Optional

from sqlalchemy import ForeignKey, Index, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.time import utcnow
from app.database.session import Base
from app.models.enums import MedicineStatus
from app.models.types import UTCDateTime, str_enum_column


class MedicineLog(Base):
    """Persists a scheduled medicine dose occurrence and elder response/retry/delivery state."""

    __tablename__ = "medicine_logs"
    __table_args__ = (
        UniqueConstraint("schedule_id", "scheduled_for", name="uq_medicine_logs_schedule_for"),
        Index("ix_medicine_logs_status_next_reminder", "status", "next_reminder_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    elder_id: Mapped[int] = mapped_column(
        ForeignKey("elder_profiles.id", ondelete="CASCADE"), nullable=False, index=True
    )
    medicine_id: Mapped[int] = mapped_column(
        ForeignKey("medicines.id", ondelete="CASCADE"), nullable=False, index=True
    )
    schedule_id: Mapped[int] = mapped_column(
        ForeignKey("schedules.id", ondelete="CASCADE"), nullable=False, index=True
    )
    status: Mapped[MedicineStatus] = mapped_column(
        str_enum_column(MedicineStatus), nullable=False, default=MedicineStatus.PENDING
    )
    delivery_status: Mapped[str] = mapped_column(
        String(40), nullable=False, default="scheduled"
    )
    response_method: Mapped[Optional[str]] = mapped_column(String(16), nullable=True)
    scheduled_for: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    triggered_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime(), nullable=True)
    responded_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime(), nullable=True)
    deferred_until: Mapped[Optional[datetime]] = mapped_column(UTCDateTime(), nullable=True)
    next_reminder_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime(), nullable=True)
    retry_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), default=utcnow, nullable=False
    )
