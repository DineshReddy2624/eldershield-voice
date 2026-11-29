"""FamilyContact SQLAlchemy ORM model for priority 1-3 escalation contacts."""

from sqlalchemy import Boolean, CheckConstraint, ForeignKey, Index, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.database.session import Base


class FamilyContact(Base):
    """Represents a prioritized emergency/caregiver contact for an elder."""

    __tablename__ = "family_contacts"
    __table_args__ = (
        UniqueConstraint("elder_id", "priority", name="uq_family_contacts_elder_priority"),
        CheckConstraint("priority BETWEEN 1 AND 3", name="ck_family_contacts_priority"),
        CheckConstraint(
            "preferred_language IN ('te', 'hi', 'ta', 'en')",
            name="ck_family_contacts_language",
        ),
        Index("ix_family_contacts_elder_id", "elder_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    elder_id: Mapped[int] = mapped_column(
        ForeignKey("elder_profiles.id", ondelete="CASCADE"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    phone: Mapped[str] = mapped_column(String(32), nullable=False)
    priority: Mapped[int] = mapped_column(Integer, nullable=False)
    preferred_language: Mapped[str] = mapped_column(String(16), nullable=False, default="en")
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
