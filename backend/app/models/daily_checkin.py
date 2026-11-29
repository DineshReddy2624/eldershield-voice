"""DailyCheckin SQLAlchemy ORM model tracking daily elder safety check-ins."""

from datetime import datetime
from typing import Optional

from sqlalchemy import ForeignKey, Index, Integer, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.database.session import Base
from app.models.enums import CheckinStatus
from app.models.types import UTCDateTime, str_enum_column


class DailyCheckin(Base):
    """Persists a scheduled daily safety check-in occurrence and reminder progression."""

    __tablename__ = "daily_checkins"
    __table_args__ = (
        UniqueConstraint("elder_id", "scheduled_for", name="uq_daily_checkins_elder_for"),
        Index("ix_daily_checkins_status_scheduled_for", "status", "scheduled_for"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    elder_id: Mapped[int] = mapped_column(
        ForeignKey("elder_profiles.id", ondelete="CASCADE"), nullable=False, index=True
    )
    scheduled_for: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    status: Mapped[CheckinStatus] = mapped_column(
        str_enum_column(CheckinStatus), nullable=False, default=CheckinStatus.PENDING
    )
    responded_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime(), nullable=True)
    reminder_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    next_reminder_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime(), nullable=True)
