"""Demo SQLAlchemy model for initial database verification and seed data."""

from datetime import datetime, timezone
from sqlalchemy import DateTime, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.database.session import Base


class DemoProfile(Base):
    """Represents a sample elder or family profile for initial demo persistence."""

    __tablename__ = "demo_profiles"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    role: Mapped[str] = mapped_column(String(32), nullable=False, default="elder")
    preferred_language: Mapped[str] = mapped_column(String(16), nullable=False, default="en")
    status_note: Mapped[str] = mapped_column(String(255), nullable=False, default="Active")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
