"""AdultNotification SQLAlchemy ORM model for translated Adult Dashboard alerts."""

from datetime import datetime
from typing import Optional

from sqlalchemy import Boolean, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.time import utcnow
from app.database.session import Base
from app.models.types import UTCDateTime


class AdultNotification(Base):
    """Persists translated notifications for the Adult Dashboard with deduplication."""

    __tablename__ = "adult_notifications"
    __table_args__ = (
        Index("ix_adult_notifications_elder_created", "elder_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    elder_id: Mapped[int] = mapped_column(
        ForeignKey("elder_profiles.id", ondelete="CASCADE"), nullable=False, index=True
    )
    medicine_log_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("medicine_logs.id", ondelete="SET NULL"), nullable=True
    )
    schedule_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    event_type: Mapped[str] = mapped_column(String(48), nullable=False)
    elder_name: Mapped[str] = mapped_column(String(120), nullable=False)
    medicine_name: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    original_transcript: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    elder_language: Mapped[str] = mapped_column(String(16), nullable=False, default="en")
    translated_message: Mapped[str] = mapped_column(Text, nullable=False)
    adult_language: Mapped[str] = mapped_column(String(16), nullable=False, default="en")
    translation_available: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    detected_intent: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    medicine_status: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    next_reminder_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime(), nullable=True)
    is_read: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    dedupe_key: Mapped[Optional[str]] = mapped_column(String(128), nullable=True, unique=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)
