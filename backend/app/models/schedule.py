"""Schedule SQLAlchemy ORM model for medicine and daily check-in schedules."""

from datetime import date, datetime
from typing import Optional

from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Index, Integer, String, Text, text
from sqlalchemy.orm import Mapped, mapped_column

from app.database.session import Base
from app.models.enums import ScheduleKind
from app.models.types import str_enum_column


class Schedule(Base):
    """Represents a recurring daily schedule for a medicine reminder or safety check-in."""

    __tablename__ = "schedules"
    __table_args__ = (
        Index(
            "uq_schedules_medicine_slot",
            "elder_id",
            "kind",
            "medicine_id",
            "scheduled_time",
            unique=True,
            sqlite_where=text("medicine_id IS NOT NULL"),
            postgresql_where=text("medicine_id IS NOT NULL"),
        ),
        Index(
            "uq_schedules_checkin_slot",
            "elder_id",
            "kind",
            "scheduled_time",
            unique=True,
            sqlite_where=text("medicine_id IS NULL"),
            postgresql_where=text("medicine_id IS NULL"),
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    elder_id: Mapped[int] = mapped_column(
        ForeignKey("elder_profiles.id", ondelete="CASCADE"), nullable=False, index=True
    )
    kind: Mapped[ScheduleKind] = mapped_column(
        str_enum_column(ScheduleKind), nullable=False
    )
    medicine_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("medicines.id", ondelete="CASCADE"), nullable=True, index=True
    )
    scheduled_time: Mapped[str] = mapped_column(String(16), nullable=False)
    timezone: Mapped[str] = mapped_column(String(64), nullable=False, default="Asia/Kolkata")
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    recurrence_type: Mapped[str] = mapped_column(String(24), nullable=False, default="DAILY")
    start_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    end_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
