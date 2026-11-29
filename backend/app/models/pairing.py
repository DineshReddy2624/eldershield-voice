"""PairingSession and ElderDevice SQLAlchemy ORM models."""

from datetime import datetime
from typing import Optional

from sqlalchemy import Boolean, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.time import utcnow
from app.database.session import Base
from app.models.types import UTCDateTime


class PairingSession(Base):
    """Tracks QR / manual pairing requests from creation through Adult approval."""

    __tablename__ = "pairing_sessions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    elder_id: Mapped[int] = mapped_column(
        ForeignKey("elder_profiles.id", ondelete="CASCADE"), nullable=False, index=True
    )
    adult_user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    pairing_token_hash: Mapped[str] = mapped_column(
        String(128), unique=True, index=True, nullable=False
    )
    pairing_code_hash: Mapped[str] = mapped_column(
        String(128), index=True, nullable=False
    )
    status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="WAITING_FOR_ELDER", index=True
    )
    requested_device_name: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    requested_device_info: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    claim_token_hash: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    requested_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime(), nullable=True)
    approved_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime(), nullable=True)
    consumed_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime(), nullable=True)
    session_claimed_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime(), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), default=utcnow, nullable=False
    )


class ElderDevice(Base):
    """Represents a paired elder device with its own revocable authentication session."""

    __tablename__ = "elder_devices"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    elder_id: Mapped[int] = mapped_column(
        ForeignKey("elder_profiles.id", ondelete="CASCADE"), nullable=False, index=True
    )
    device_identifier: Mapped[str] = mapped_column(
        String(128), unique=True, index=True, nullable=False
    )
    device_name: Mapped[str] = mapped_column(String(120), nullable=False, default="Elder Phone")
    session_token_hash: Mapped[str] = mapped_column(
        String(128), unique=True, index=True, nullable=False
    )
    refresh_token_hash: Mapped[Optional[str]] = mapped_column(
        String(128), unique=True, index=True, nullable=True
    )
    paired_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), default=utcnow, nullable=False
    )
    last_seen_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime(), nullable=True)
    revoked_at: Mapped[Optional[datetime]] = mapped_column(UTCDateTime(), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
